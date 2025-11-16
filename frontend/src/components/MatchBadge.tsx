import React from 'react';
import { CheckCircle, AlertCircle, HelpCircle } from 'lucide-react';

interface MatchBadgeProps {
  confidence?: number;
  matchType?: 'exact' | 'high' | 'medium' | 'low' | null;
  isExact?: boolean;
  className?: string;
}

const MatchBadge: React.FC<MatchBadgeProps> = ({ 
  confidence, 
  matchType, 
  isExact, 
  className = '' 
}) => {
  // Determine match type from confidence if not provided
  let badgeType = matchType;
  if (!badgeType && confidence !== undefined) {
    if (isExact || confidence === 100) {
      badgeType = 'exact';
    } else if (confidence >= 90) {
      badgeType = 'high';
    } else if (confidence >= 70) {
      badgeType = 'medium';
    } else {
      badgeType = 'low';
    }
  }

  if (!badgeType) {
    return null;
  }

  const getBadgeConfig = () => {
    switch (badgeType) {
      case 'exact':
        return {
          icon: <CheckCircle size={16} />,
          label: 'Exact Match',
          colorClass: 'exact',
        };
      case 'high':
        return {
          icon: <CheckCircle size={16} />,
          label: `${confidence}% Match`,
          colorClass: 'high',
        };
      case 'medium':
        return {
          icon: <HelpCircle size={16} />,
          label: `${confidence}% Match`,
          colorClass: 'medium',
        };
      case 'low':
        return {
          icon: <AlertCircle size={16} />,
          label: `${confidence}% Match`,
          colorClass: 'low',
        };
      default:
        return null;
    }
  };

  const config = getBadgeConfig();
  if (!config) {
    return null;
  }

  return (
    <span className={`match-badge ${config.colorClass} ${className}`}>
      {config.icon}
      <span>{config.label}</span>

      <style>{`
        .match-badge {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          padding: 4px 8px;
          border-radius: 4px;
          font-size: 12px;
          font-weight: 600;
          white-space: nowrap;
        }

        .match-badge.exact {
          background-color: #c6f6d5;
          color: #22543d;
        }

        .match-badge.high {
          background-color: #bee3f8;
          color: #1a365d;
        }

        .match-badge.medium {
          background-color: #feebc8;
          color: #7c2d12;
        }

        .match-badge.low {
          background-color: #fed7d7;
          color: #742a2a;
        }

        .match-badge svg {
          flex-shrink: 0;
        }
      `}</style>
    </span>
  );
};

export default MatchBadge;
