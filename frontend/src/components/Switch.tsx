interface Props {
  label: string;
  on: boolean;
  onChange: (on: boolean) => void;
  disabled?: boolean;
}

/** An on/off switch like the ones in iPhone settings. */
export function Switch({ label, on, onChange, disabled }: Props) {
  return (
    <label className={`switch ${disabled ? "disabled" : ""}`}>
      <span>{label}</span>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={label}
        disabled={disabled}
        className={on ? "on" : ""}
        onClick={() => onChange(!on)}
      >
        <i />
      </button>
    </label>
  );
}
