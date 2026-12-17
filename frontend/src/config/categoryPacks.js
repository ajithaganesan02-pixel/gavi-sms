export const CATEGORY_PACK_META = {
  BUSINESS: {
    badge: 'Business / Supermarket Pack',
    subtitle: 'Staff Shift, Salary Credit, Stock Arrival alerts & Employee directory.',
    notesPlaceholder: 'e.g. Morning Shift / Cashier / Godown',
    auditButtonLabel: 'Export Staff SMS Report (CSV)',
  },
  SCHOOL: {
    badge: 'School / College Pack',
    subtitle: 'Parents, Teachers, Students groups with Absent Alert, Fee & Exam Circulars.',
    notesPlaceholder: 'e.g. Grade 8-A / Class Teacher / Roll #12',
    auditButtonLabel: 'Export Parent & Circular Proof (CSV)',
  },
  GOVERNMENT: {
    badge: 'Government / MLA Office Pack',
    subtitle: 'Govt Staffs & Field Officers notices with official Delivery Audit Proof.',
    notesPlaceholder: 'e.g. VAO / Revenue Dept / Ward 14',
    auditButtonLabel: 'Download Official Delivery Audit Proof (CSV)',
  },
  GENERAL: {
    badge: 'Standard SMS Workspace',
    subtitle: 'Quick SMS, reusable templates, contact groups, and delivery tracking.',
    notesPlaceholder: 'e.g. Role / Department / Notes',
    auditButtonLabel: 'Export Delivery Audit Report (CSV)',
  },
};

export function getCategoryMeta(category) {
  return CATEGORY_PACK_META[category] || CATEGORY_PACK_META.GENERAL;
}
