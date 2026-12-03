// Ideias: the forum everyone who uses the system shares, to help each other, suggest improvements and report
// bugs. Each topic and comment shows its author's name; the e-mail only if they chose to show it ("Mostrar
// meu e-mail", remembered in this browser). Who voted is not shown. A topic closes when two different
// people press "Feito" (the improvement was made, the bug fixed). Commenting or voting changes only that
// part of the page, from what the API answers: the page is never reloaded.
import * as api from "../api.js";
import { N_, t } from "../i18n.js";
import type { Post, Topic, TopicDetail, TopicKind } from "../types.js";
import {
  errorMessage, field, formatDate, formDialog, h, loading, notify, render, whileDisabled,
} from "../util.js";

type View = "open" | "closed" | "all";
const VIEWS: [View, string][] = [["open", N_("Abertos")], ["closed", N_("Encerrados")], ["all", N_("Todos")]];
const KINDS: Record<TopicKind, string> = { idea: N_("Ideia"), bug: N_("Bug") };
let view: View = "open";

/** "Mostrar meu e-mail": off until the person turns it on; the last choice is kept in this browser. */
const EMAIL_KEY = "pulse.forum.showEmail";
function showEmailBox(id: string): HTMLLabelElement {
  let saved = false;
  try { saved = localStorage.getItem(EMAIL_KEY) === "1"; } catch { /* no storage */ }
  const box = h("input", { id, type: "checkbox", checked: saved, onchange: () => {
    try { localStorage.setItem(EMAIL_KEY, box.checked ? "1" : "0"); } catch { /* no storage */ }
  } });
  return h("label", { className: "chip show-email" }, box, t("Mostrar meu e-mail"));
}
const checked = (label: HTMLLabelElement): boolean => (label.querySelector("input") as HTMLInputElement).checked;

/** "Ana Souza · ana@x.com" (the e-mail only if they chose to show it); "você" on this person's own. */
function byline(item: Topic | Post): HTMLElement {
  return h("span", { className: "author" }, h("strong", {}, item.author_name || t("Sem nome")),
    item.author_email && [" · ", h("a", { href: `mailto:${item.author_email}` }, item.author_email)],
    item.mine && h("span", { className: "muted" }, ` (${t("você")})`));
}

export async function mount(area: HTMLElement): Promise<void> {
  const list = h("div", { id: "topic-list" });
  const tabs = h("div", { className: "tabs", role: "tablist" });
  const drawTabs = () => render(tabs, VIEWS.map(([key, label]) => h("button", { role: "tab",
    "aria-selected": String(key === view), onclick: () => { view = key; drawTabs(); void load(); } }, t(label))));

  let request = 0;
  async function load(): Promise<void> {
    const mine = ++request;
    render(list, loading());
    try {
      const topics = await api.forum.list(view);
      if (mine === request) drawList(topics);
    } catch (error) { if (mine === request) render(list, h("p", { className: "notice" }, errorMessage(error))); }
  }

  function drawList(topics: Topic[]): void {
    if (!topics.length) {
      return render(list, h("div", { className: "card empty-state" }, h("h2", {}, t("Nenhum tópico")),
        h("p", { className: "muted" }, view === "closed" ? t("Nenhum tópico encerrado ainda.")
          : t("Tem uma ideia ou achou um bug? Abra um tópico."))));
    }
    render(list, h("div", { className: "card list-card" }, h("ul", { className: "item-list" }, topics.map((topic) =>
      h("li", { className: "list-item clickable", tabIndex: 0, "data-topic": topic.title,
        onclick: () => void openTopic(area, topic.id, show),
        onkeydown: (e: KeyboardEvent) => { if (e.key === "Enter") void openTopic(area, topic.id, show); } },
      h("div", { className: "list-main" },
        h("div", { className: "list-title" }, h("strong", {}, topic.title)),
        topicMeta(topic)),
      h("span", { className: "chevron", "aria-hidden": "true" }, "›"))))));
  }

  function show(): void {
    render(area,
      h("div", { className: "row" }, h("h1", {}, t("Ideias")),
        h("button", { className: "primary", id: "new-topic", onclick: () => topicForm((topic) => {
          view = "open";
          void openTopic(area, topic.id, show);
        }) }, t("Novo tópico"))),
      h("p", { className: "muted forum-intro" },
        t("Um espaço para nos ajudarmos e melhorarmos a ferramenta: sugira melhorias, relate bugs, tire dúvidas."),
        " ", t("Um tópico se encerra quando {count} pessoas marcam que foi feito.", { count: 2 })),
      tabs, list);
    drawTabs();
    void load();
  }
  show();
}

/** Ideia / Bug, how it stands, the comments and the votes to close. */
function topicMeta(topic: Topic): HTMLElement {
  return h("div", { className: "task-meta" },
    h("span", { className: `badge topic-${topic.kind}` }, t(KINDS[topic.kind])),
    topic.closed_at && h("span", { className: "badge APPROVED" }, t("Encerrado")),
    byline(topic),
    h("span", {}, t("{count} comentário(s)", { count: topic.comments })),
    !topic.closed_at && h("span", {}, t("Feito: {votes} de {needed}",
      { votes: topic.close_votes, needed: topic.close_votes_needed })),
    h("span", {}, formatDate(topic.closed_at || topic.last_activity_at)));
}

/** A topic's page: its text, the comments, the comment box and the "Feito" vote. */
async function openTopic(area: HTMLElement, id: string, back: () => void): Promise<void> {
  render(area, loading());
  window.scrollTo(0, 0);
  let topic: TopicDetail;
  try { topic = await api.forum.get(id); }
  catch (error) { return render(area, h("p", { className: "notice" }, errorMessage(error))); }

  const meta = h("div");
  const posts = h("ul", { className: "item-list", id: "topic-posts" });
  const vote = h("div", { className: "topic-vote" });
  const reply = h("div");

  /** The API answered with the topic as it is now: only the parts that change are redrawn. */
  function update(fresh: TopicDetail): void {
    topic = fresh;
    render(meta, topicMeta(topic));
    drawPosts();
    drawVote();
    drawReply();
  }

  function drawPosts(): void {
    render(posts, topic.posts.length ? topic.posts.map((post) => h("li", { className: "list-item post" },
      h("div", { className: "list-main" },
        h("div", { className: "post-head" }, byline(post), h("span", { className: "muted" }, ` · ${formatDate(post.created_at)}`)),
        h("p", { className: "notes" }, post.body))))
      : h("li", { className: "muted empty-posts" }, t("Nenhum comentário ainda.")));
  }

  function drawVote(): void {
    if (topic.closed_at) {
      return render(vote, h("p", { className: "notice-ok" },
        t("Encerrado em {date}: foi feito.", { date: formatDate(topic.closed_at) })));
    }
    const button = h("button", { className: topic.voted_close ? "secondary" : "primary", id: "vote-close",
      onclick: () => void whileDisabled(button, async () => {
        try {
          const fresh = await api.forum.voteClose(topic.id, !topic.voted_close);
          notify(fresh.closed_at ? t("Tópico encerrado.")
            : fresh.voted_close ? t("Voto registrado.") : t("Voto retirado."));
          update(fresh);
        } catch (error) { notify(errorMessage(error), true); }
      }) }, topic.voted_close ? t("Retirar meu voto") : t("Marcar como feito"));
    render(vote, h("p", { className: "muted" },
      t("Já foi implementado ou corrigido? Quando {needed} pessoas marcarem, o tópico se encerra ({votes} até agora).",
        { needed: topic.close_votes_needed, votes: topic.close_votes })), button);
  }

  function drawReply(): void {
    if (topic.closed_at) return render(reply);
    const body = h("textarea", { id: "post-body", rows: 3, maxLength: 2000, required: true,
      placeholder: t("Escreva um comentário") });
    const send = h("button", { className: "primary", type: "submit" }, t("Comentar"));
    const email = showEmailBox("post-email");
    const form = h("form", { className: "card", id: "post-form" },
      h("label", { htmlFor: "post-body" }, t("Comentário")), body, h("div", { className: "actions" }, send, email));
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!body.value.trim()) return;
      void whileDisabled(send, async () => {
        try {
          update(await api.forum.comment(topic.id, body.value, checked(email)));
          notify(t("Comentário publicado."));
          posts.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        } catch (error) { notify(errorMessage(error), true); }
      });
    });
    render(reply, form);
  }

  render(area,
    h("button", { className: "link back", onclick: back }, `‹ ${t("Ideias")}`),
    h("h1", { id: "topic-title" }, topic.title),
    meta,
    topic.body && h("div", { className: "card" }, h("p", { className: "notes topic-body" }, topic.body)),
    h("div", { className: "card" }, vote),
    h("h2", {}, t("Comentários")),
    h("div", { className: "card list-card" }, posts),
    reply);
  update(topic);
}

/** Novo tópico: an idea or a bug, a title and the details. */
function topicForm(done: (topic: Topic) => void): void {
  const kind = h("select", { id: "topic-kind" }, (Object.keys(KINDS) as TopicKind[]).map((k) =>
    h("option", { value: k }, t(KINDS[k]))));
  const title = h("input", { id: "topic-title-input", required: true, maxLength: 150 });
  const body = h("textarea", { id: "topic-body", rows: 5, maxLength: 4000 });
  const email = showEmailBox("topic-email");
  formDialog(t("Novo tópico"), [
    field(t("Tipo"), kind),
    field(t("Título"), title),
    field(t("Detalhes"), body),
    email,
    h("p", { className: "muted hint" }, t("O tópico mostra o seu nome; o e-mail, só se você marcar.")),
  ], async () => {
    const topic = await api.forum.create({ kind: kind.value as TopicKind, title: title.value, body: body.value,
      show_email: checked(email) });
    notify(t("Tópico criado."));
    done(topic);
  }, t("Publicar"));
}
