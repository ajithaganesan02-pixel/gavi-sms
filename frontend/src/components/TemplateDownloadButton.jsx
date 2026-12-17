import React, { useEffect, useState } from 'react';
import { ChevronDown, Download, FileSpreadsheet, FileText, HelpCircle } from 'lucide-react';

const TEMPLATE_HELP_TEXT =
  'Download the template, fill in your contact details using Excel or LibreOffice, then upload it here.';

export function TemplateDownloadButton({ downloadingFormat = '', onDownload, showHelp = true }) {
  const [open, setOpen] = useState(false);
  const [showTip, setShowTip] = useState(false);

  useEffect(() => {
    if (!open && !showTip) return undefined;
    const handleDocClick = () => {
      setOpen(false);
      setShowTip(false);
    };
    window.addEventListener('click', handleDocClick);
    return () => window.removeEventListener('click', handleDocClick);
  }, [open, showTip]);

  return (
    <div
      style={{
        position: 'relative',
        display: 'inline-flex',
        alignItems: 'center',
        gap: '0.35rem',
      }}
      onClick={(e) => e.stopPropagation()}
    >
      <button
        type="button"
        className="btn btn-secondary btn-sm"
        onClick={() => {
          setShowTip(false);
          setOpen((prev) => !prev);
        }}
        disabled={Boolean(downloadingFormat)}
        aria-expanded={open}
      >
        <Download size={14} color="#2563eb" />
        {downloadingFormat ? 'Downloading...' : 'Download Template'}
        <ChevronDown size={14} />
      </button>

      {showHelp && (
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          style={{ padding: '0.36rem 0.45rem', color: 'var(--text-muted)' }}
          title={TEMPLATE_HELP_TEXT}
          aria-label="Template download guidance"
          onMouseEnter={() => setShowTip(true)}
          onMouseLeave={() => setShowTip(false)}
          onClick={() => {
            setOpen(false);
            setShowTip((prev) => !prev);
          }}
        >
          <HelpCircle size={14} />
        </button>
      )}

      {showHelp && showTip && (
        <div
          role="tooltip"
          style={{
            position: 'absolute',
            top: 'calc(100% + 6px)',
            right: 0,
            zIndex: 45,
            width: '260px',
            padding: '0.6rem 0.75rem',
            borderRadius: '10px',
            background: '#0f172a',
            color: '#f8fafc',
            fontSize: '0.76rem',
            lineHeight: 1.45,
            boxShadow: '0 10px 25px rgba(15, 23, 42, 0.22)',
          }}
        >
          {TEMPLATE_HELP_TEXT}
        </div>
      )}

      {open && (
        <div
          className="inbox-menu-popover"
          role="menu"
          style={{ top: 'calc(100% + 6px)', right: 0, width: '196px' }}
        >
          <button
            type="button"
            className="inbox-menu-item"
            onClick={() => {
              setOpen(false);
              onDownload?.('csv');
            }}
          >
            <FileText size={14} color="#16a34a" />
            Download CSV
          </button>
          <button
            type="button"
            className="inbox-menu-item"
            onClick={() => {
              setOpen(false);
              onDownload?.('xlsx');
            }}
          >
            <FileSpreadsheet size={14} color="#15803d" />
            Download Excel (.xlsx)
          </button>
        </div>
      )}
    </div>
  );
}
