"""
AI assistant API (phase 1: read-only).

POST /api/v1/assistant/chat  {messages: [{role, content}, ...]}
  -> text/event-stream; each event is one JSON object: status | table | answer | error | done
Every conversation turn is recorded in inventory.assistant_audit_log.
"""
import json

from flask import Blueprint, Response, jsonify, request, stream_with_context
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import text

from models import db, user_label

assistant_bp = Blueprint('assistant', __name__)

MAX_HISTORY = 20          # messages kept from the conversation
MAX_MESSAGE_CHARS = 8000  # per message

_audit_table_ready = False


def _ensure_audit_table():
    global _audit_table_ready
    if _audit_table_ready:
        return
    db.session.execute(text('''
        CREATE TABLE IF NOT EXISTS inventory.assistant_audit_log (
            id            BIGSERIAL PRIMARY KEY,
            created_at    TIMESTAMP NOT NULL DEFAULT now(),
            user_email    TEXT,
            question      TEXT,
            answer        TEXT,
            tool_calls    JSONB,
            model         TEXT,
            provider      TEXT,
            input_tokens  INTEGER,
            output_tokens INTEGER,
            error         TEXT
        )'''))
    db.session.commit()
    _audit_table_ready = True


def _write_audit(user, question, audit, error):
    try:
        _ensure_audit_table()
        db.session.execute(text('''
            INSERT INTO inventory.assistant_audit_log
                (user_email, question, answer, tool_calls, model, provider, input_tokens, output_tokens, error)
            VALUES (:u, :q, :a, CAST(:t AS JSONB), :m, :p, :i, :o, :e)'''), {
            'u': user, 'q': question, 'a': audit.get('answer'), 't': json.dumps(audit.get('tool_calls', [])),
            'm': audit.get('model'), 'p': audit.get('provider'), 'i': audit.get('input_tokens'),
            'o': audit.get('output_tokens'), 'e': error})
        db.session.commit()
    except Exception as e:  # the audit log must never break the chat
        db.session.rollback()
        print(f'⚠️ assistant audit log failed: {e}')


@assistant_bp.route('/chat', methods=['POST'])
@jwt_required()
def chat():
    from services.assistant import agent

    user = user_label(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    history = [
        {'role': m.get('role'), 'content': str(m.get('content', ''))[:MAX_MESSAGE_CHARS]}
        for m in (data.get('messages') or [])[-MAX_HISTORY:]
        if m.get('role') in ('user', 'assistant') and str(m.get('content', '')).strip()
    ]
    # The conversation must start with the user and end with the new user message
    while history and history[0]['role'] != 'user':
        history.pop(0)
    if not history or history[-1]['role'] != 'user':
        return jsonify({'isSuccess': False, 'message': 'Send the conversation ending with your question.'}), 400
    question = history[-1]['content']

    def events():
        error = None
        audit = {}
        for event in agent.run(history, user_email=user):
            if event['type'] == 'done':
                audit = event['audit']
                yield f"data: {json.dumps({'type': 'done'})}\n\n"
                continue
            if event['type'] == 'error':
                error = event['message']
            yield f'data: {json.dumps(event, default=str)}\n\n'
        _write_audit(user, question, audit, error)

    return Response(stream_with_context(events()), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})
