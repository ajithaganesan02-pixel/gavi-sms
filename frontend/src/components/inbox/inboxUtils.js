import {
  Building2,
  Car,
  GraduationCap,
  HeartPulse,
  Landmark,
  MessageSquare,
  Shield,
  Users,
} from 'lucide-react';

export function truncateOverview(text, maxLen = 58) {
  const flat = String(text || '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!flat) return '—';
  if (flat.length <= maxLen) return flat;
  return `${flat.slice(0, maxLen).trimEnd()}...`;
}

export function formatInboxTimestamp(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '—';
  return dt.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

export function formatFullTimestamp(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '—';
  return dt.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
}

const AVATAR_STYLES = [
  { key: 'SCHOOL', bg: '#f3e8ff', color: '#7c3aed', Icon: GraduationCap },
  { key: 'COLLEGE', bg: '#f3e8ff', color: '#7c3aed', Icon: GraduationCap },
  { key: 'GOVERNMENT', bg: '#dcfce7', color: '#059669', Icon: Landmark },
  { key: 'POLICE', bg: '#e0f2fe', color: '#0284c7', Icon: Shield },
  { key: 'DRIVING_SCHOOL', bg: '#fef3c7', color: '#d97706', Icon: Car },
  { key: 'HOSPITAL', bg: '#fee2e2', color: '#dc2626', Icon: HeartPulse },
  { key: 'BUSINESS', bg: '#dbeafe', color: '#2563eb', Icon: Building2 },
  { key: 'NGO', bg: '#fce7f3', color: '#db2777', Icon: Users },
  { key: 'GENERAL', bg: '#eff6ff', color: '#2563eb', Icon: MessageSquare },
];

export function resolveAvatarMeta(groupName, orgCategory) {
  const hint = `${groupName || ''} ${orgCategory || ''}`.toUpperCase();
  if (
    hint.includes('STUDENT') ||
    hint.includes('TEACHER') ||
    hint.includes('PARENT') ||
    hint.includes('FACULTY') ||
    hint.includes('SCHOOL') ||
    hint.includes('COLLEGE')
  ) {
    return AVATAR_STYLES[0];
  }
  if (
    hint.includes('GOVT') ||
    hint.includes('CITIZEN') ||
    hint.includes('BENEFICIARY') ||
    hint.includes('WARD') ||
    hint.includes('GOVERNMENT')
  ) {
    return AVATAR_STYLES[2];
  }
  if (hint.includes('POLICE') || hint.includes('OFFICER') || hint.includes('PATROL')) {
    return AVATAR_STYLES[3];
  }
  if (hint.includes('DRIVING') || hint.includes('LEARNER') || hint.includes('INSTRUCTOR')) {
    return AVATAR_STYLES[4];
  }
  if (
    hint.includes('PATIENT') ||
    hint.includes('HOSPITAL') ||
    hint.includes('DOCTOR') ||
    hint.includes('MEDICAL')
  ) {
    return AVATAR_STYLES[5];
  }
  if (hint.includes('NGO') || hint.includes('VOLUNTEER') || hint.includes('DONOR')) {
    return AVATAR_STYLES[7];
  }
  if (
    hint.includes('EMPLOYEE') ||
    hint.includes('BUSINESS') ||
    hint.includes('VENDOR') ||
    hint.includes('CUSTOMER') ||
    hint.includes('SALES')
  ) {
    return AVATAR_STYLES[6];
  }
  return (
    AVATAR_STYLES.find((s) => s.key === String(orgCategory || '').toUpperCase()) || AVATAR_STYLES[6]
  );
}
