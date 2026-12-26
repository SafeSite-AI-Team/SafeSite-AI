import { useEffect, useRef, useState } from 'react';
import { Check, Monitor, Moon, Sun } from 'lucide-react';
import { useTheme, type ThemePreference } from '../../context/ThemeContext';

const OPTIONS: Array<{
  value: ThemePreference;
  label: string;
  description: string;
  icon: typeof Moon;
}> = [
  {
    value: 'dark',
    label: 'Dark Theme',
    description: 'Deep navy & orange accents',
    icon: Moon,
  },
  {
    value: 'light',
    label: 'Light Theme',
    description: 'Light slate & white cards',
    icon: Sun,
  },
  {
    value: 'system',
    label: 'System Default',
    description: 'Match OS appearance',
    icon: Monitor,
  },
];

export function ThemeSwitcher({ compact = false }: { compact?: boolean }) {
  const { preference, resolvedTheme, setPreference } = useTheme();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onOutside = (evt: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(evt.target as Node)) {
        setOpen(false);
      }
    };
    const onEscape = (evt: KeyboardEvent) => {
      if (evt.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    document.addEventListener('keydown', onEscape);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      document.removeEventListener('keydown', onEscape);
    };
  }, []);

  const ActiveIcon =
    preference === 'system' ? Monitor : resolvedTheme === 'dark' ? Moon : Sun;
  const activeLabel =
    preference === 'system'
      ? 'System'
      : preference === 'dark'
        ? 'Dark'
        : 'Light';

  return (
    <div className="popover-anchor" ref={containerRef}>
      <button
        type="button"
        className={compact ? 'icon-btn' : 'theme-trigger-btn'}
        aria-label={`Theme switcher (current: ${activeLabel})`}
        aria-haspopup="menu"
        aria-expanded={open}
        title={`Theme: ${activeLabel}`}
        onClick={() => setOpen((prev) => !prev)}
      >
        <ActiveIcon size={16} />
        {!compact && <span className="hide-mobile">{activeLabel}</span>}
      </button>

      {open && (
        <div
          className="popover-panel theme-menu"
          role="menu"
          aria-label="Choose color theme"
        >
          <div className="popover-header">
            <span className="popover-title">Appearance</span>
          </div>
          {OPTIONS.map((opt) => {
            const Icon = opt.icon;
            const selected = preference === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                role="menuitemradio"
                aria-checked={selected}
                className={`popover-item theme-option ${selected ? 'selected' : ''}`}
                onClick={() => {
                  setPreference(opt.value);
                  setOpen(false);
                }}
              >
                <span className="theme-option-icon">
                  <Icon size={15} />
                </span>
                <span className="theme-option-copy">
                  <span className="theme-option-label">{opt.label}</span>
                  <span className="theme-option-desc">{opt.description}</span>
                </span>
                {selected && <Check size={14} className="theme-option-check" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
