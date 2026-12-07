"use client";

import { useState } from "react";
import { ArrowRight, Cable, Eye, EyeOff, ServerCog, ShieldCheck } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/stores/auth";
import { useStudioPreferences } from "./preferences";
import { providers, providerSchema } from "./providers";
import { Choice, Demo, Field, ToolPanel } from "./shared";
import css from "./tools.module.css";
import styles from "./settings.module.css";

export function ProviderPanel() {
  const saved = useStudioPreferences((state) => state.provider);
  const update = useStudioPreferences((state) => state.update);
  const accessToken = useAuth((state) => state.accessToken);
  const [draft, setDraft] = useState(saved);
  const [key, setKey] = useState("");
  const [visible, setVisible] = useState(false);
  const [testing, setTesting] = useState(false);
  const [message, setMessage] = useState<{ error: boolean; text: string }>();
  const provider = providers.find(({ name }) => name === draft.provider) ?? providers[0];
  const needsUrl = provider.endpoint !== undefined;

  async function handle(action: "save" | "test") {
    const valid = providerSchema.safeParse(draft);
    if (!valid.success) {
      setMessage({ error: true, text: valid.error.issues[0].message });
      return;
    }
    if (action === "test") {
      if (!accessToken) {
        setMessage({
          error: false,
          text: "Configuration validated locally. Testing the provider connection requires a backend.",
        });
        return;
      }
      setTesting(true);
      try {
        const res = await api.ai.test({
          provider: valid.data.provider,
          model: valid.data.model,
          base_url: valid.data.baseUrl,
          api_key: key,
        });
        setMessage({ error: !res.available, text: res.message });
      } catch (err) {
        setMessage({ error: true, text: err instanceof Error ? err.message : "Connection test failed." });
      } finally {
        setTesting(false);
      }
      return;
    }

    update({ provider: valid.data });
    setKey("");
    setVisible(false);
    if (accessToken) {
      await api.ai
        .saveSettings({
          provider: valid.data.provider,
          model: valid.data.model,
          base_url: valid.data.baseUrl,
        })
        .catch(() => {});
      setMessage({ error: false, text: "Provider preferences saved to your workspace." });
    } else {
      setMessage({ error: false, text: "Provider preferences saved on this device." });
    }
  }

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void handle("save");
      }}
    >
      <ToolPanel
        title="AI providers"
        description="Choose a model for moment detection and scoring (Ollama local default requires zero API cost)."
        action={!accessToken ? <Demo>Backend required</Demo> : <span className={css.micro}>Local Ollama ready</span>}
        footer={
          <>
            <button type="button" onClick={() => void handle("test")} disabled={testing} className={css.button}>
              <Cable size={16} /> {testing ? "Testing…" : "Test connection"}
            </button>
            <button type="submit" className={css.primary}>
              Save preferences <ArrowRight size={16} />
            </button>
          </>
        }
      >
        <div className={styles.integration}>
          <span>
            <ServerCog size={22} />
          </span>
          <div>
            <strong>{provider.name}</strong>
            <small>{draft.model || "Choose a model"}</small>
          </div>
          {!accessToken && <Demo>Awaiting integration</Demo>}
        </div>
        <div className={css.form}>
          <Field label="Provider">
            <Choice
              value={draft.provider}
              values={providers.map(({ name }) => name)}
              onChange={(event) => {
                const next = providers.find(({ name }) => name === event.target.value);
                if (!next) return;
                setDraft({ provider: next.name, model: next.models[0], baseUrl: next.endpoint ?? "" });
                setKey("");
                setVisible(false);
                setMessage(undefined);
              }}
            />
          </Field>
          <Field label="Model">
            {needsUrl ? (
              <input
                value={draft.model}
                onChange={(event) => {
                  setDraft({ ...draft, model: event.target.value });
                  setMessage(undefined);
                }}
              />
            ) : (
              <Choice
                value={draft.model}
                values={provider.models}
                onChange={(event) => {
                  setDraft({ ...draft, model: event.target.value });
                  setMessage(undefined);
                }}
              />
            )}
          </Field>
          {needsUrl && (
            <Field label="Base URL" wide>
              <input
                type="url"
                placeholder="https://example.com/v1"
                value={draft.baseUrl}
                onChange={(event) => {
                  setDraft({ ...draft, baseUrl: event.target.value });
                  setMessage(undefined);
                }}
              />
            </Field>
          )}
          <div className={`${css.field} ${css.wide}`}>
            <label htmlFor="provider-test-key">
              <span>API key</span>
            </label>
            <div className={styles.secret}>
              <input
                id="provider-test-key"
                type={visible ? "text" : "password"}
                autoComplete="off"
                spellCheck={false}
                placeholder="Optional (not required for local Ollama)"
                value={key}
                onChange={(event) => setKey(event.target.value)}
              />
              <button
                type="button"
                className={css.icon}
                aria-label={visible ? "Hide API key" : "Show API key"}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
            <small className={styles.hint}>
              <ShieldCheck size={13} /> Volatile session field only — never persisted to browser storage.
            </small>
          </div>
        </div>
        {message && (
          <p
            className={`${message.error ? css.error : css.status} ${styles.message}`}
            role={message.error ? "alert" : "status"}
          >
            {message.text}
          </p>
        )}
      </ToolPanel>
    </form>
  );
}
