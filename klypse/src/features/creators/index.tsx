"use client";

import { useRef, useState, type CSSProperties } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Check, Clock3, Film, Languages, Plus, Settings2, Trash2, Users } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useStudio } from "@/stores/studio";
import type { Creator } from "@/types/studio";
import { Choice, Field, ToolHeader } from "../settings/shared";
import css from "../settings/tools.module.css";
import styles from "./creators.module.css";

const schema = z.object({
  name: z.string().trim().min(2, "Enter a name with at least two characters.").max(50),
  avatar: z.string().trim().max(3, "Use up to three initials."),
  color: z.string().regex(/^#[\da-f]{6}$/i),
  language: z.string().min(1),
  captionStyle: z.string().min(1),
  aspectRatio: z.string().min(1),
  clipDuration: z.number().int().min(5, "Choose at least 5 seconds.").max(180, "Choose 180 seconds or less."),
  aiPreference: z.string().min(1),
  publishingPreference: z.string().min(1),
});
type Values = z.infer<typeof schema>;

const defaults: Values = {
  name: "", avatar: "", color: "#dcf66b", language: "English", captionStyle: "Minimal",
  aspectRatio: "9:16", clipDuration: 30, aiPreference: "Balanced", publishingPreference: "YouTube",
};
const choices: { name: "language" | "aspectRatio" | "captionStyle" | "aiPreference" | "publishingPreference"; label: string; values: string[] }[] = [
  { name: "language", label: "Preferred language", values: ["English","French","German","Hindi","Japanese","Portuguese","Spanish"] },
  { name: "aspectRatio", label: "Default aspect ratio", values: ["9:16","1:1","16:9","4:5"] },
  { name: "captionStyle", label: "Default caption style", values: ["Minimal","Bold Creator","Dynamic"] },
  { name: "aiPreference", label: "AI preference", values: ["Balanced","Strong hooks","Storytelling","Educational"] },
  { name: "publishingPreference", label: "Publishing preference", values: ["YouTube","Instagram","TikTok","Manual export"] },
];

function CreatorForm({ item, submit }: { item?: Creator; submit: (values: Values) => void }) {
  const initialValues = item ?? defaults;
  const { register, handleSubmit, formState: { errors } } = useForm({
    resolver: zodResolver(schema), defaultValues: initialValues,
  });
  return <form noValidate onSubmit={handleSubmit((values) => {
    const initials = values.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("");
    submit({ ...values, avatar: (values.avatar || initials).toUpperCase() });
  })}>
    <div className={css.form}>
      <Field label="Creator name" error={errors.name?.message} wide><input placeholder="e.g. Harvest Films" {...register("name")} /></Field>
      <Field label="Avatar initials" hint="Optional. Defaults to your initials."><input maxLength={3} placeholder="HF" {...register("avatar")} /></Field>
      <Field label="Workspace color"><input type="color" {...register("color")} /></Field>
      {choices.map(({ name, label, values }) => <Field label={label} key={name}>
        <Choice values={[...new Set([...values, initialValues[name]])]} {...register(name)} />
      </Field>)}
      <Field label="Clip duration (seconds)" error={errors.clipDuration?.message}>
        <input type="number" min="5" max="180" {...register("clipDuration", { valueAsNumber: true })} />
      </Field>
    </div>
    <div className={css.dialogFoot}><DialogClose className={css.button} type="button">Cancel</DialogClose><button className={css.primary}>{item ? "Save changes" : "Create creator"}<ArrowRight size={16} /></button></div>
  </form>;
}

type DialogState = { kind: "new" } | { kind: "edit" | "remove"; item: Creator };

export function Creators() {
  const creators = useStudio((state) => state.creators);
  const projects = useStudio((state) => state.projects);
  const activeId = useStudio((state) => state.activeCreatorId);
  const add = useStudio((state) => state.addCreator);
  const update = useStudio((state) => state.updateCreator);
  const remove = useStudio((state) => state.removeCreator);
  const switchTo = useStudio((state) => state.setActiveCreator);
  const [dialog, setDialog] = useState<DialogState>({ kind: "new" });
  const [open, setOpen] = useState(false);
  const [feedback, setFeedback] = useState("");
  const trigger = useRef<HTMLButtonElement | null>(null);
  const newButton = useRef<HTMLButtonElement>(null);
  const deleting = dialog.kind === "remove" ? dialog.item : undefined;
  const editing = dialog.kind === "edit" ? dialog.item : undefined;
  const destination = creators.find(({ id }) => id === activeId && id !== deleting?.id) ?? creators.find(({ id }) => id !== deleting?.id);

  function show(next: DialogState, button: HTMLButtonElement) {
    trigger.current = button;
    setFeedback(""); setDialog(next); setOpen(true);
  }
  function save(values: Values) {
    if (editing) update(editing.id, values);
    else add({ id: crypto.randomUUID(), ...values });
    setFeedback(editing ? "Creator settings saved." : values.name + " was created.");
    setOpen(false);
  }

  return <div className={css.page}>
    <ToolHeader label="Workspace library" title="Creators" description="Give each channel its own creative defaults and project library." actions={
      <button ref={newButton} className={css.primary} onClick={(event) => show({ kind: "new" }, event.currentTarget)}><Plus size={18} /> New creator</button>
    } />
    <div className={styles.summary}>
      <span><Users size={21} /></span><div><strong>{creators.length} {creators.length === 1 ? "workspace" : "workspaces"}</strong><p>Manage defaults for each channel.</p></div>
      <div className={styles.current}><small>Current workspace</small><strong>{creators.find(({ id }) => id === activeId)?.name}</strong></div>
    </div>
    {feedback && <p className={`${css.status} ${styles.feedback}`} role="status">{feedback}</p>}
    <div className={css.grid}>
      {creators.map((item) => {
        const count = projects.filter(({ creatorId }) => creatorId === item.id).length;
        const active = activeId === item.id;
        return <article className={styles.card} data-active={active} key={item.id} style={{ "--avatar-color": item.color } as CSSProperties}>
          <div className={styles.art} aria-hidden="true"><div><i /><i /><i /></div></div>
          <div className={styles.body}>
            <div className={styles.identity}><span>{item.avatar}</span><div><h2>{item.name}</h2><p>{count} {count === 1 ? "project" : "projects"}</p></div>{active && <small><Check size={12} /> Active workspace</small>}</div>
            <div className={styles.metadata}><span><Languages size={15} />{item.language}</span><span><Film size={15} />{item.aspectRatio}</span><span><Clock3 size={15} />{item.clipDuration}s</span></div>
          </div>
          <footer className={styles.actions}>
            {active ? <button className={css.button} onClick={(event) => show({ kind: "edit", item }, event.currentTarget)}><Settings2 size={15} /> Creator settings</button> :
              <button className={css.primary} onClick={() => { switchTo(item.id); setFeedback("Switched to " + item.name + "."); }}>Switch workspace <ArrowRight size={15} /></button>}
            {!active && <button className={css.icon} aria-label={"Creator settings for " + item.name} onClick={(event) => show({ kind: "edit", item }, event.currentTarget)}><Settings2 size={16} /></button>}
            {creators.length > 1 && <button className={css.icon} aria-label={"Delete " + item.name} onClick={(event) => show({ kind: "remove", item }, event.currentTarget)}><Trash2 size={15} /></button>}
          </footer>
        </article>;
      })}
    </div>
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className={css.dialog} onCloseAutoFocus={(event) => {
        event.preventDefault(); (trigger.current?.isConnected ? trigger.current : newButton.current)?.focus();
      }}>
        <DialogTitle>{deleting ? "Delete creator" : editing ? "Creator settings" : "Create creator"}</DialogTitle>
        <DialogDescription className={css.muted}>{deleting
          ? projects.some(({ creatorId }) => creatorId === deleting.id)
            ? `Remove ${deleting.name}. Its projects will move to ${destination?.name ?? "another workspace"}.`
            : `Remove ${deleting.name} from this device.`
          : "Set defaults for clips you make in this workspace."}</DialogDescription>
        {deleting ? <div className={css.dialogFoot}><DialogClose className={css.button}>Cancel</DialogClose><button className={css.danger} onClick={() => {
          remove(deleting.id); setFeedback(deleting.name + " was deleted."); setOpen(false);
        }}><Trash2 size={15} /> Delete creator</button></div> : <CreatorForm key={editing?.id ?? "new"} item={editing} submit={save} />}
      </DialogContent>
    </Dialog>
  </div>;
}
