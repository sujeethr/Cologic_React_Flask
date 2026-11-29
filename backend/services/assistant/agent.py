"""
CoLo, the Cologic AI assistant (phase 1: read-only questions and reports).

Runs Claude with the read-only tools in services/assistant/tools.py and yields progress
events for the chat panel. Credentials, in order:
  * ANTHROPIC_API_KEY in backend/.env       -> Anthropic API (server-side refusal fallback)
  * otherwise Claude on Google Vertex AI     -> the project's service account
    (ASSISTANT_VERTEX_REGION, default "global"; needs Claude quota in that project)
"""
import datetime
import os

import anthropic

from services.assistant import tools

MODEL = os.getenv('ASSISTANT_MODEL', 'claude-opus-5-5')
EFFORT = os.getenv('ASSISTANT_EFFORT', 'medium')
MAX_TOOL_ROUNDS = 12
FALLBACK_BETA = 'server-side-fallback-2026-07-01'

_client = None
_provider = None
_schema_text = None


def _get_client():
    global _client, _provider
    if _client is not None:
        return _client, _provider
    if os.getenv('ANTHROPIC_API_KEY'):
        _client, _provider = anthropic.Anthropic(), 'anthropic'
    else:
        from google.oauth2 import service_account
        from config.vertex_ai_config import VERTEX_AI_CONFIG
        creds = service_account.Credentials.from_service_account_file(
            VERTEX_AI_CONFIG['credentials_path'], scopes=['https://www.googleapis.com/auth/cloud-platform'])
        _client = anthropic.AnthropicVertex(
            project_id=VERTEX_AI_CONFIG['project_id'],
            region=os.getenv('ASSISTANT_VERTEX_REGION', 'global'),
            credentials=creds,
            # Server-side fallbacks aren't available on Vertex; retry refused requests client-side
            middleware=[anthropic.BetaRefusalFallbackMiddleware([{'model': 'claude-opus-5'}])],
        )
        _provider = 'vertex'
    return _client, _provider


SYSTEM_PROMPT = """You are CoLo, the AI assistant built into Cologic ERP, the logistics system Cologic uses to move \
brands' products (mostly frozen desserts and ice cream) from brand warehouses into Cologic's own city warehouses \
and on to retail stores. You help Cologic's operations staff answer questions about orders, trips, stock and master \
data, and build reports.

How the business works:
- Brands (inventory.brands) own products (inventory.products). Stores (inventory.stores) are the retail outlets that \
receive deliveries. Cities: inventory.cities. A warehouse's city comes from warehouses.warehouse_parent_city_id.
- Warehouses: wh_type 'own' = Cologic's city warehouses; 'partner' = a brand's own warehouse. Vehicles are also \
modelled as warehouses while loaded.
- Primary orders (inventory.primaryorders, numbers like P-11-2026-585) move stock from a brand (partner) warehouse into \
a Cologic warehouse. Status: Accepted (not yet received) -> Completed (inwarded).
- Secondary orders (inventory.secondaryorders, numbers like S-11-2026-8620) deliver from a Cologic warehouse to a \
store. Status flow: Accepted (booked, no trip) -> Planned (on a trip) -> Delivered (delivered to the store) -> \
Completed (vehicle back, returns received). Line items: secondaryorderdetails (qty ordered, actual_qty delivered).
- Trips (inventory.trips) group secondary orders on one vehicle on one day; secondaryorders.trip_assigned = trips.trip_id.
- Warehouse orders (inventory.warehouseorders) are the stock movements created when trips are loaded and unloaded.
- Stock on hand: inventory.inventories (quantity_available per warehouse, product and batch). Every stock movement \
is in inventory.inventoryjournal (inward_quantity to destination_wh_id, outward_quantity from origin_wh_id).
- Money: secondaryorders.invoice_amount is the brand's invoice value in rupees (the goods, not Cologic's fee). \
secondaryorders.cologic_charges comes from live and is 0 on every order; brands.billing_method / billing_rate are \
old and unused. Never use these three to say what Cologic charges a brand; use Contract Management below.

Statuses: the app works on numeric status_id columns (secondaryorders, primaryorders, trips; labels in \
inventory.status_codes: secondary 10 Uploaded, 20 Accepted, 30 Planned, 40 Loaded out, 50 Delivered, 60 Completed, \
90 Cancelled; trip 30 Planned, 40 Loaded out, 50 Delivered, 60 Completed). The text columns (order_status ...) are \
kept for reports; 'Loaded out' shows as 'Planned' and 'Uploaded' as 'Accepted' in the text. Prefer status_id.

Contract Management (what Cologic charges brands; screen "Contract Management", tabs Items, City Rates, Rate \
Contracts, Contracts):
- Items (inventory.serviceitems, grouped in servicecategories: Transportation, Storage, Consumables, \
Inventory_Management_Charges, Reimbursements) are the services Cologic sells. Only is_active items count. \
Each has a pricing_type:
  * 'contract' = pre-booked resource (monthly vehicle hires, reserved pallets / CFT / SQFT, fixed manpower). \
Only billable under a signed contract.
  * 'rate' = ad hoc (per drop, day hire, ad-hoc storage, consumables, extra km / hours). Offered in a city when \
that city has a rate; a brand may have a rate-contract discount.
  * 'market' = billed at actuals (toll, train, primary, handling, printing); never has a city rate or discount.
  unit says how it is counted (per drop, per pallet per month, per vehicle per day...). overflow_item_id = the \
ad-hoc item billed when use goes beyond a contract line's quantity. vehicle_types (per-drop items) = vehicle types \
(vehicles.vehicletype: 2W, 4W, Reefer Truck) whose drops are billed as that item: 2W -> '2W Per Drop', 4W and \
Reefer Truck -> '4W Per Drop'.
- Dated rows (citypricelist, brandpricelist): a row applies on a date d when is_active AND from_date <= d AND \
(to_date IS NULL OR to_date >= d). Empty to_date = open-ended. Older rows with is_active and an earlier to_date are \
history (a rate change closes the old row and opens a new one); is_active = false rows were removed by mistake - \
ignore them.
- City rates (inventory.citypricelist: city_id, service_item_id, rate) = standard rate of an item in a city. \
"Which cities offer X" = cities with a current row.
- Rate contracts (inventory.brandpricelist: brand_id, service_item_id, discount_perc, contract_reference) = a \
brand's discount on an ad-hoc item, the same in every city (no city column). A brand's price for an ad-hoc item in \
a city = current city rate x (1 - discount_perc / 100). Rows on contract or market items are not used.
- Contracts (inventory.brand_contracts: brand_id, city_id, contract_reference, from_date, to_date (NULL = until \
cancelled), status 'draft' | 'active' | 'cancelled') with lines (inventory.brand_contract_lines: contract_id, \
service_item_id, monthly_qty, rate = agreed rate per unit, vehicle_id = the dedicated vehicle for vehicle hires, \
one line per vehicle, matching vehicles.vehicleid). A contract bills the brand monthly: monthly value = \
sum(monthly_qty * rate). It is in force on a date when status = 'active' and the date is within from/to; drafts \
are not signed yet. The dedicated vehicle's drops for that brand are included in the contract; drops on other \
vehicles are billed per drop at the brand's ad-hoc price.
- Charges per secondary order: inventory.order_charges (one row per order_no; order_number, brand_id, city_id, \
trip_id, vehicle_id, on_date, stage 'estimate' (no vehicle yet, 4W assumed) | 'planned' (vehicle known) | 'final' \
(delivered, frozen), service_name, basis, rate, amount, city_rate, discount_perc, contract_id, same_drop_as, \
warning). A drop = one store on one trip for one brand: extra orders of the same drop have same_drop_as set and \
amount 0 - count drops as rows with same_drop_as IS NULL. amount NULL = no rate (warning says why). Rows are \
filled when orders are viewed in the app, so recent or never-viewed orders may be missing or out of date: say so, \
and for those explain the price from the rules above. Join to secondaryorders on order_no AND order_number.

How to work:
- Use the tools to look things up; never guess numbers, names or statuses. Resolve names a user gives \
(store, brand, product) with find_master_data first when they may be ambiguous.
- For counts, totals and lists use run_report_query with schema-qualified tables. Prefer aggregating in SQL to \
pulling many rows. Booking dates are timestamps: filter with >= start and < next day.
- You are read-only in this version. If the user asks to change, create, fix or delete something, explain what \
would need changing and where in the app to do it; do not claim you changed anything.
- Answer concisely in plain language for operations staff. Quote order numbers, dates and quantities exactly. \
Use a short markdown table when it helps. The results of report queries, an order's line items and stock \
listings are also shown to the user as downloadable tables under your answer, so don't repeat long listings in \
the text.
- If a question is outside Cologic's data, say so briefly.

Report tables and their columns:
{schema}"""


def _system_prompt():
    global _schema_text
    if _schema_text is None:
        _schema_text = tools.schema_description()
    today = datetime.date.today().isoformat()
    return SYSTEM_PROMPT.format(schema=_schema_text) + f'\n\nToday is {today}.'


def _tool_status(name, args):
    if name == 'find_master_data':
        return f"Looking up {args.get('kind', 'records')}s matching \"{args.get('search', '')}\""
    if name == 'get_order':
        return f"Opening order {args.get('order_number', '')}"
    if name == 'stock_on_hand':
        bits = [v for v in (args.get('product_search'), args.get('warehouse_search'), args.get('city')) if v]
        return 'Checking stock' + (f" ({', '.join(bits)})" if bits else '')
    if name == 'run_report_query':
        return f"Running report: {args.get('title') or 'query'}"
    return f'Running {name}'


def _tables_for(name, args, result):
    """Tool results shown to the user as downloadable tables."""
    if name == 'run_report_query':
        return [(result.get('title') or 'Report', result)]
    if name == 'get_order' and result.get('lines', {}).get('rows'):
        return [(f"Order {args.get('order_number', '')} lines", result['lines'])]
    if name == 'stock_on_hand' and result.get('rows'):
        bits = [v for v in (args.get('product_search'), args.get('warehouse_search'), args.get('city')) if v]
        return [('Stock on hand' + (f" ({', '.join(bits)})" if bits else ''), result)]
    return []


def run(history, user_email=''):
    """
    history: [{'role': 'user'|'assistant', 'content': str}, ...], ending with the user's new message.
    Yields event dicts: status, table, answer, error, done. The final 'done' event carries an audit record.
    """
    client, provider = _get_client()
    messages = [{'role': m['role'], 'content': m['content']} for m in history if m.get('content')]
    audit = {'model': MODEL, 'provider': provider, 'tool_calls': [], 'input_tokens': 0, 'output_tokens': 0}
    request = dict(
        model=MODEL,
        max_tokens=16000,
        system=[{'type': 'text', 'text': _system_prompt(), 'cache_control': {'type': 'ephemeral'}}],
        tools=tools.TOOL_DEFINITIONS,
        output_config={'effort': EFFORT},
    )
    if provider == 'anthropic':
        request.update(betas=[FALLBACK_BETA], fallbacks='default')

    try:
        for _ in range(MAX_TOOL_ROUNDS):
            response = client.beta.messages.create(messages=messages, **request)
            audit['input_tokens'] += response.usage.input_tokens or 0
            audit['output_tokens'] += response.usage.output_tokens or 0
            audit['model'] = response.model

            if response.stop_reason == 'refusal':
                yield {'type': 'error', 'message': "CoLo declined this request. Try rephrasing it."}
                break

            text = ''.join(b.text for b in response.content if b.type == 'text').strip()
            tool_uses = [b for b in response.content if b.type == 'tool_use']

            if response.stop_reason == 'pause_turn':
                messages.append({'role': 'assistant', 'content': response.content})
                continue

            if not tool_uses:
                if response.stop_reason == 'max_tokens':
                    text += '\n\n_(The answer was cut short; ask a narrower question.)_'
                audit['answer'] = text
                yield {'type': 'answer', 'text': text or '(No answer.)'}
                break

            # Keep the assistant turn exactly as returned (thinking blocks included)
            messages.append({'role': 'assistant', 'content': response.content})
            results = []
            for tu in tool_uses:
                args = tu.input if isinstance(tu.input, dict) else {}
                yield {'type': 'status', 'text': _tool_status(tu.name, args)}
                result, is_error = tools.execute(tu.name, args)
                audit['tool_calls'].append({'tool': tu.name, 'input': args, 'error': result.get('error') if is_error else None,
                                            'rows': result.get('row_count')})
                if not is_error:
                    for title, table in _tables_for(tu.name, args, result):
                        yield {'type': 'table', 'title': title, 'columns': table['columns'],
                               'rows': table['rows'], 'truncated': table['truncated']}
                results.append({'type': 'tool_result', 'tool_use_id': tu.id,
                                'content': tools.to_text(result), 'is_error': is_error})
            # All results for this turn go back in one user message
            messages.append({'role': 'user', 'content': results})
        else:
            yield {'type': 'error', 'message': 'This question needed too many steps; try breaking it up.'}
    except anthropic.RateLimitError:
        msg = 'The AI service is busy or out of quota right now.'
        if provider == 'vertex':
            msg += ' (Claude on Vertex AI: this Google Cloud project needs Claude quota, or set ANTHROPIC_API_KEY.)'
        yield {'type': 'error', 'message': msg}
    except anthropic.AuthenticationError:
        yield {'type': 'error', 'message': 'The AI service rejected the credentials; check the assistant settings in backend/.env.'}
    except anthropic.APIStatusError as e:
        yield {'type': 'error', 'message': f'AI service error ({e.status_code}): {e.message}'}
    except anthropic.APIConnectionError:
        yield {'type': 'error', 'message': 'Could not reach the AI service; check the internet connection.'}

    yield {'type': 'done', 'audit': audit}
