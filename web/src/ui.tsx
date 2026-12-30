import React, { useLayoutEffect, useRef } from "react";
import {
  X,
  TrendingUp,
  TrendingDown,
  Minus,
  ArrowUp,
  Sparkles,
  ArrowUpRight,
} from "lucide-react";

export const names: Record<string, string> = {
  X5: "X5 Group",
  MGNT: "Магнит",
  AFLT: "Аэрофлот",
  PIKK: "ПИК",
  CHMF: "Северсталь",
  PHOR: "ФосАгро",
  NLMK: "НЛМК",
  ROSN: "Роснефть",
  TATN: "Татнефть",
  LKOH: "Лукойл",
  SMLT: "Самолёт",
  MOEX: "Мосбиржа",
  GAZP: "Газпром",
  YDEX: "Яндекс",
  MTSS: "МТС",
};
const profile: Record<string, [string, string, string]> = {
  X5: ["X5", "#139857", "Продуктовый ритейл"],
  YDEX: ["Я", "#f0432c", "Технологии"],
  MGNT: ["М", "#e02145", "Продуктовый ритейл"],
  AFLT: ["А", "#1173cf", "Авиаперевозки"],
  PIKK: ["П", "#fc672a", "Недвижимость"],
  SMLT: ["С", "#3062e6", "Недвижимость"],
  GAZP: ["Г", "#007abc", "Нефть и газ"],
  LKOH: ["Л", "#cd2046", "Нефть и газ"],
  TATN: ["Т", "#008773", "Нефть и газ"],
  PHOR: ["Ф", "#2757bd", "Химическая промышленность"],
  MTSS: ["М", "#ea1f32", "Телекоммуникации"],
  NLMK: ["Н", "#2e4bad", "Металлургия"],
};
export function Logo({ ticker }: { ticker: string }) {
  const [letters, color] = profile[ticker] || [ticker.slice(0, 2), "#6853d5"];
  return (
    <span
      aria-hidden
      className="avatar monogram"
      style={{ backgroundColor: color }}
    >
      {letters}
    </span>
  );
}
export const sector = (ticker: string) => profile[ticker]?.[2];
export const fmt = (x: number, n = 2) =>
  x == null || !Number.isFinite(x)
    ? "—"
    : x.toLocaleString("ru-RU", { maximumFractionDigits: n });
export const pct = (x: number) => fmt(x * 100, 1) + "%";
export function Delta({
  value,
  points = false,
}: {
  value: number;
  points?: boolean;
}) {
  const Icon = value > 0 ? TrendingUp : value < 0 ? TrendingDown : Minus;
  return (
    <span
      className={"delta " + (value > 0 ? "gain" : value < 0 ? "loss" : "flat")}
    >
      <Icon size={15} />
      {value > 0 ? "+" : ""}
      {fmt(value)}
      {points ? " п.п." : "%"}
    </span>
  );
}
export function Segments({
  label,
  items,
  value,
  change,
  disabled = false,
}: {
  label: string;
  items: [string, React.ReactNode][];
  value: string;
  change: (k: string) => void;
  disabled?: boolean;
}) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {items.map(([k, text]) => (
        <button
          type="button"
          title={
            typeof text === "string"
              ? undefined
              : React.isValidElement<{ "aria-label"?: string }>(text)
                ? text.props["aria-label"]
                : undefined
          }
          disabled={disabled}
          aria-pressed={k === value}
          onClick={() => change(k)}
          key={k}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const el = ref.current!;
    el.showModal();
    el.querySelector<HTMLInputElement>("input")?.focus();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      aria-label={title}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="popup">
        <div className="between">
          <h2>{title}</h2>
          <button className="iconbtn" aria-label="Закрыть" onClick={onClose}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

// A ribbon of cubic curves in the assistant panel. No remote assets.
function Ribbon() {
  return (
    <svg
      viewBox="0 0 480 184"
      preserveAspectRatio="none"
      className="ai-silk"
      aria-hidden
    >
      <defs>
        <linearGradient id="silk" x1="0" y1="0" x2="1" y2="0">
          <stop stopColor="#e9ddff" stopOpacity=".08" />
          <stop offset=".35" stopColor="#cabbff" />
          <stop offset=".55" stopColor="#cbb9ff" />
          <stop offset=".84" stopColor="#fcf6ff" />
          <stop offset="1" stopColor="#7bdaff" />
        </linearGradient>
      </defs>
      <g fill="none" stroke="url(#silk)" strokeWidth=".9">
        {Array.from({ length: 37 }, (_, i) => {
          const a = i / 36;
          return (
            <path
              key={i}
              opacity={0.3 + 0.32 * Math.sin(a * Math.PI)}
              d={`M-12 ${150 - a * 62} C 93 ${-65 + a * 148},132 ${210 - a * 178},236 ${112 + a * 6} S 396 ${-70 + a * 227},510 ${75 - a * 62}`}
            />
          );
        })}
      </g>
      <g fill="#fff" opacity=".8">
        {[
          [67, 125, 1.8],
          [122, 31, 2],
          [402, 150, 1.4],
          [280, 32, 1.5],
          [297, 115, 2.1],
          [355, 57, 1.1],
          [326, 24, 1],
          [142, 112, 1],
          [375, 23, 1],
        ].map(([x, y, r]) => (
          <circle key={x} cx={x} cy={y} r={r} />
        ))}
        <path d="M183 64q1 7 7 8-6 1-7 8-1-7-7-8 6-1 7-8M321 123q1 5 5 6-4 1-5 6-1-5-5-6 4-1 5-6" />
      </g>
    </svg>
  );
}

type AssistantProps = {
  company: string;
  ask: (s: string) => void;
  suggestions: [string, string][];
  busy: boolean;
  open?: () => void;
};
export function Assistant({
  company,
  ask,
  suggestions,
  busy,
  open,
}: AssistantProps) {
  const [draft, setDraft] = React.useState("");
  function send(q: string) {
    if (busy || q.trim().length < 2) return;
    ask(q.trim());
    setDraft("");
  }
  return (
    <section className={"assistant " + (open ? "compact" : "expanded")}>
      <Ribbon />
      <div className="between">
        <h2>
          <Sparkles size={22} strokeWidth={1.8} />
          AI-аналитик
        </h2>
        {open && (
          <button
            className="iconbtn glass"
            onClick={open}
            aria-label="Открыть AI-аналитика"
          >
            <ArrowUpRight size={19} />
          </button>
        )}
      </div>
      <p>Задайте вопрос по отчётности {company}</p>
      <div className="prompts">
        {suggestions.map(([label, q]) => (
          <button
            className="glass"
            disabled={busy}
            onClick={() => send(q)}
            key={q}
          >
            {label}
          </button>
        ))}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(draft);
        }}
      >
        <input
          aria-label="Вопрос"
          value={draft}
          placeholder="Спросите о компании…"
          onChange={(e) => setDraft(e.target.value)}
          minLength={2}
          maxLength={400}
          required
        />
        <button
          aria-label="Отправить вопрос"
          disabled={busy}
          className="iconbtn"
        >
          <ArrowUp size={21} />
        </button>
      </form>
    </section>
  );
}
