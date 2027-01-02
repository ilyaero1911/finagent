import { useState, useEffect } from "react";
import {
  Sparkles,
  ArrowUpRight,
  Trash2,
  ShieldCheck,
  ChevronDown,
  Send,
} from "lucide-react";
import { fmt } from "./ui";

async function request(path: string, method = "GET", body?: unknown) {
  const r = await fetch("/api/studio/" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Не удалось выполнить запрос. Проверьте данные и доступ.",
    );
  return data;
}
const labels: Record<string, string> = {
  revenue: "Выручка",
  profit: "Чистая прибыль",
  margin: "Маржа, %",
  cash: "Деньги",
  equity: "Капитал",
  assets: "Активы",
  liquidity: "Ликвидность, ×",
  debt: "Заёмные средства",
  net: "Чистый долг",
  growth: "Рост выручки, %",
};
function Evidence({ report: r }: any) {
  return (
    <section className="scard">
      <h2>
        {r.ticker} · {r.standard}
      </h2>
      <small>Данные отчётности · млн ₽, кроме коэффициентов</small>
      <div className="stable">
        <table>
          <thead>
            <tr>
              <th>Показатель</th>
              {r.years.map((x: any) => (
                <th key={x.year}>
                  <a href={x.url} target="_blank" rel="noreferrer">
                    {x.year} ↗
                  </a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(labels)
              .filter(([k]) => r.years.some((x: any) => x.values[k] != null))
              .map(([k, v]) => (
                <tr key={k}>
                  <td>{v}</td>
                  {r.years.map((x: any) => (
                    <td key={x.year}>
                      {x.values[k] == null ? "—" : fmt(x.values[k], 2)}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      {r.analysis.length > 0 && <p>{r.analysis.join(" ")}</p>}
    </section>
  );
}

export function Copilot({ items, code }: any) {
  const [std, choose] = useState(
    items
      .find((x: any) => x.ticker === code)
      ?.accounts.some((a: any) => a.standard === "МСФО")
      ? "МСФО"
      : "РСБУ",
  );
  const firms = items.filter((x: any) =>
    x.accounts.some((a: any) => a.standard === std),
  );
  const [symbols, select] = useState<string[]>(
    firms.some((x: any) => x.ticker === code) ? [code] : [],
  );
  const [q, set] = useState(
      "Как изменилась прибыль и что стоит проверить в отчёте?",
    ),
    [remember, toggle] = useState(false),
    [status, info] = useState<any>(),
    [busy, wait] = useState(false),
    [result, show] = useState<any>(),
    [error, fail] = useState("");
  const reload = () =>
    request("copilot/status")
      .then(info)
      .catch((e) => fail(e.message));
  useEffect(() => {
    reload();
    const id = setInterval(reload, 30000);
    return () => clearInterval(id);
  }, []);
  async function ask() {
    wait(true);
    show(null);
    fail("");
    try {
      const { job } = await request("copilot", "POST", {
        question: q,
        standard: std,
        symbols,
        remember,
      });
      for (let i = 0; i < 110; i++) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        const data = await request("copilot/result/" + job);
        if (data.status === "pending") continue;
        if (data.status === "error")
          throw Error("Модель не завершила ответ. Попробуйте ещё раз.");
        show(data);
        reload();
        return;
      }
      throw Error("Истекло время ожидания. Повторите запрос.");
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="ssplit">
      <div className="sstack">
        <section className="scard ai-panel">
          <div className="between">
            <h2>
              <Sparkles /> Разбор отчётности
            </h2>
            <span className="stag">
              {status?.online
                ? "Qwen3 · на устройстве"
                : status
                  ? "Модель отключена"
                  : "Подключение…"}
            </span>
          </div>
          <div className="sbar">
            <div className="spills">
              {["МСФО", "РСБУ"].map((s) => (
                <button
                  key={s}
                  disabled={busy}
                  aria-pressed={std === s}
                  onClick={() => {
                    choose(s);
                    select(
                      symbols.filter((t) =>
                        items
                          .find((x: any) => x.ticker === t)
                          .accounts.some((a: any) => a.standard === s),
                      ),
                    );
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
            {symbols.map((t) => (
              <button
                key={t}
                className="stag"
                disabled={busy}
                onClick={() => select(symbols.filter((x) => x !== t))}
              >
                {t} ×
              </button>
            ))}
            <select
              aria-label="Добавить эмитента"
              disabled={busy || symbols.length >= 3}
              value=""
              onChange={(e) => select([...symbols, e.target.value])}
            >
              <option value="" disabled>
                + Эмитент
              </option>
              {firms
                .filter((x: any) => !symbols.includes(x.ticker))
                .map((x: any) => (
                  <option value={x.ticker} key={x.ticker}>
                    {x.ticker} · {x.name}
                  </option>
                ))}
            </select>
          </div>
          {!symbols.length && (
            <small>
              Выберите компанию с отчётностью по выбранному стандарту.
            </small>
          )}
          <textarea
            disabled={busy}
            aria-label="Вопрос локальному аналитику"
            maxLength={400}
            rows={3}
            value={q}
            onChange={(e) => set(e.target.value)}
          />
          <div className="sbar">
            {[
              "Что изменилось в структуре долга?",
              "Сравни динамику выручки и прибыли",
              "Какие риски видны в отчётности?",
            ].map((x) => (
              <button
                disabled={busy}
                className="stag"
                key={x}
                onClick={() => set(x)}
              >
                {x}
              </button>
            ))}
          </div>
          <div className="between">
            <label className="ai-check">
              <input
                type="checkbox"
                checked={remember}
                disabled={busy}
                onChange={() => toggle(!remember)}
              />{" "}
              Использовать и сохранять историю
            </label>
            <button
              className="btn btn-primary"
              disabled={busy || !status?.online || !q.trim() || !symbols.length}
              onClick={ask}
            >
              <Send size={16} /> {busy ? "Анализирую…" : "Спросить Qwen3"}
            </button>
          </div>
          <small>
            До трёх компаний. Модель получает динамику последнего года и
            сигналы. Цифры в таблицах берутся из отчётности. Ответ может
            содержать ошибки.
          </small>
          {status && !status.online && (
            <small>
              Откройте «Запустить-Enterprise.command» на Mac с настроенной
              моделью.
            </small>
          )}
          {error && <p role="alert">{error}</p>}
        </section>
        {result && (
          <>
            <section className="scard" aria-live="polite">
              <small>
                {result.model} · учтено диалогов {result.history}
              </small>
              <b>{result.question}</b>
              <p style={{ whiteSpace: "pre-line" }}>{result.answer}</p>
            </section>
            {result.records.map((r: any) => (
              <Evidence key={r.ticker} report={r} />
            ))}
          </>
        )}
      </div>
      <section className="scard">
        <h2>
          <ShieldCheck /> Память аналитика
        </h2>
        <small>
          До 40 ответов за 90 дней на этом устройстве. В контекст попадут три
          последних диалога по выбранным компаниям и стандарту. История видна
          всем, кто входит под тем же логином. Без сохранения запрос и ответ
          удаляются примерно через 10 минут при работающей модели.
        </small>
        {status?.history?.length ? (
          <>
            {status.history.map((r: any, i: number) => (
              <details key={i}>
                <summary>
                  {r.symbols.join(" · ")} · {r.at.slice(0, 10)}
                  <br />
                  {r.question}
                </summary>
                <p>{r.answer}</p>
                <button
                  className="stag"
                  disabled={busy}
                  onClick={() => {
                    set(r.question);
                    choose(r.standard);
                    select(r.symbols);
                  }}
                >
                  Вернуть вопрос
                </button>
              </details>
            ))}
            <button
              className="btn"
              disabled={busy}
              onClick={async () => {
                if (
                  confirm(
                    "Удалить все сохранённые диалоги этой учётной записи?",
                  )
                )
                  try {
                    await request("copilot/memory", "DELETE");
                    show(null);
                    reload();
                  } catch (e: any) {
                    fail(e.message);
                  }
              }}
            >
              <Trash2 size={16} /> Очистить память
            </button>
          </>
        ) : (
          <span className="stag">Сохранённых диалогов нет</span>
        )}
      </section>
    </div>
  );
}
const fields = [
  ["assets", "Активы · 1600", 100],
  ["equity", "Капитал · 1300", 35],
  ["profit", "Прибыль · 2400", 6],
  ["revenue", "Выручка · 2110", 150],
  ["cl", "Краткосрочные обязательства · 1500", 24],
  ["ca", "Оборотные активы · 1200", 40],
  ["cash", "Деньги · 1250", 4],
] as const;
export function Distress() {
  const [r, show] = useState<any>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  return (
    <details className="scard ai-panel">
      <summary className="between">
        <h2>
          <ShieldCheck /> Риск банкротства
        </h2>
        <span className="stag">
          Исследовательская модель <ChevronDown size={16} />
        </span>
      </summary>
      <p>
        Сравните баланс с выборкой российских предприятий. Начальные значения
        условные. Введите все строки РСБУ в одинаковых единицах.
      </p>
      <form
        className="sstack"
        onChange={() => {
          show(null);
          fail("");
        }}
        onSubmit={async (e) => {
          e.preventDefault();
          wait(true);
          try {
            const data: Record<string, string> = {};
            new FormData(e.currentTarget).forEach((value, k) => {
              data[k] = String(value);
            });
            show(await request("distress", "POST", data));
          } catch (e: any) {
            fail(e.message);
          } finally {
            wait(false);
          }
        }}
      >
        <fieldset className="sgrid" disabled={busy}>
          <label>
            Отрасль
            <select name="sector">
              <option value="C">C · Производство</option>
              <option value="F">F · Строительство</option>
            </select>
          </label>
          {fields.map(([id, text, v]) => (
            <label key={id}>
              {text}
              <input
                name={id}
                type="number"
                step="any"
                required
                defaultValue={v}
              />
            </label>
          ))}
        </fieldset>
        <div className="sbar">
          <button className="btn btn-primary" disabled={busy}>
            Рассчитать ранг
          </button>
          <small>
            Без названия компании и ИНН. Для кредитных решений не подходит.
          </small>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {r && (
        <div className="sduo">
          <div className="skpi">
            <small>
              {r.backend} · {r.version}
            </small>
            <strong>
              {r.percentile == null
                ? "За пределами модели"
                : r.percentile + "-й процентиль"}
            </strong>
            {r.percentile != null && (
              <>
                <meter min={0} max={100} value={r.percentile} />
                <small>
                  Чем выше ранг, тем выше относительный риск в общей выборке.
                  Вероятность и срок банкротства неизвестны.
                </small>
                {r.drivers.map((d: any) => (
                  <div key={d.name}>
                    {d.impact > 0 ? "↑" : "↓"} {d.name}
                  </div>
                ))}
              </>
            )}
            {r.outside.length > 0 && (
              <small>Нетипичные значения · {r.outside.join(", ")}</small>
            )}
          </div>
          <div className="skpi">
            <b>Ограниченная точность</b>
            <p>
              За 2023 год в выборке {r.metrics.n} компаний, из них{" "}
              {r.metrics.cases} с меткой банкротства. Проверка на пяти
              разбиениях, без проверки на более позднем периоде.
            </p>
            <small>
              ROC AUC {fmt(r.metrics.auroc, 3)} · AP {fmt(r.metrics.ap, 3)} ·
              доля случаев {fmt(r.metrics.base * 100, 2)}%
            </small>
            <a
              href="https://github.com/miiidved/russian-bankruptcy-dataset/tree/fa85df3b990842f7382cf974587da293db84f192"
              target="_blank"
              rel="noreferrer"
            >
              М. Харитонова · RFSD · CC BY 4.0 <ArrowUpRight size={14} />
            </a>
          </div>
        </div>
      )}
    </details>
  );
}
export function Tft({ m, x }: any) {
  const [h, select] = useState("5");
  if (!m?.horizons) return null;
  const v = m.horizons[h],
    band = x.tft?.bands[h],
    scale = band ? Math.max(...band.map(Math.abs), 0.01) : 1;
  const pos = (n: number) => 50 + (n / scale) * 47 + "%";
  return (
    <section className="scard ai-panel">
      <div className="between">
        <h2>Temporal Fusion Transformer</h2>
        <div className="spills">
          {["1", "5", "10"].map((a) => (
            <button aria-pressed={a === h} key={a} onClick={() => select(a)}>
              {a} {a === "1" ? "сессия" : "сессий"}
            </button>
          ))}
        </div>
      </div>
      {band && v.loss < v.base ? (
        <>
          <small>
            {x.ticker} · изменение цены от закрытия {x.tft.day} · без дивидендов
          </small>
          <div className="between">
            {band.map((n: number, i: number) => (
              <div key={i}>
                <small>{["Квантиль 10%", "Медиана", "Квантиль 90%"][i]}</small>
                <h2>{fmt(n, 2)}%</h2>
              </div>
            ))}
          </div>
          <div className="ai-range">
            <span style={{ left: pos(band[0]), right: pos(-band[2]) }} />
            <i style={{ left: pos(band[1]) }} />
          </div>
        </>
      ) : (
        <p>Для этой даты или горизонта нет прогноза, прошедшего проверку.</p>
      )}
      <small>
        Интервал покрыл {fmt(100 * v.coverage, 1)}% наблюдений на горизонте {h}.
        Квантильная ошибка {fmt(v.loss, 3)} против {fmt(v.base, 3)} у
        исторических квантилей. Меньше — лучше. Тест по рынку с {m.start} по{" "}
        {m.end} · {m.test} наблюдений. Будущая доходность неизвестна.
      </small>
    </section>
  );
}
const tones: Record<string, string> = {
  negative: "Негативный",
  positive: "Позитивный",
  neutral: "Нейтральный",
};
export function Sentiment({ n }: any) {
  if (!n) return null;
  return (
    <details>
      <summary className="stag">
        {tones[n.consensus] || "Нет уверенного согласия"} · FinBERT{" "}
        <ChevronDown size={14} />
      </summary>
      <p>{n.translation}</p>
      <small>
        {["rubert", "finbert"].map((k, i) => (
          <span key={k}>
            {i ? " · FinBERT" : "RuBERT"} — {tones[n[k].label]}{" "}
            {fmt(n[k].score * 100, 1)}%
          </span>
        ))}
      </small>
    </details>
  );
}
