/**
 * 족보 문항 사이트 교정(2026-12-10-jokbo-site-fix): 관리자에게만 답 아래 「문항 수정」, 폼이 지금 값 전부를 보내고
 * 저장하면 문제·답 묶음(따로 그려진다)이 함께 고친 문항으로 바뀐다. `?student=1`이면 학생으로 본다.
 */
import React from "react";
import { createRoot } from "react-dom/client";
import "../src/styles/base.css";
import "../src/jokbo/jokbo.css";
import { JokboBody } from "../src/jokbo/JokboBody";
import { fixPathOf } from "../src/jokbo/JokboFix";
import type { JokboItem } from "../src/types/jokbo";

const student = new URLSearchParams(location.search).has("student");
const sent: { method: string; path: string; body: any }[] = [];
const item: JokboItem = {
  id: "ev1~mr_6_2022_14", setId: "mr-L6", year: 2022, yearLabel: "2022", number: 14,
  stem: "코호트 대상자 중 감염된 660명을 환자군, 감염되지 않은 660명을 대조군으로 선정하였다. 이 연구의 설계는 무엇인가?",
  choices: ["후향적 코호트 연구", "코호트 내 환자 대조군 연구", "환자 코호트 연구", "단면연구", "무작위배정 임상시험"],
  answers: [5], answerMode: "one_of", selectCount: 1, answerStatus: "key", allCorrect: false, verification: "pending",
  explanation: { text: "답안지는 5로 적혀 있으나 근거상 2다.", caution: "답안지 오기로 보인다.", basis: { kind: "knowledge" }, answerCheck: "doubt",
    choiceNotes: ["오답", "근거상 정답일 수 있음.", "오답", "오답", "정답. (답안지 기준)"] },
};
window.fetch = async (input, init) => {
  const path = new URL(String(input), location.origin).pathname;
  let result: object;
  if (path === "/api/me") result = { id: "me", isAdmin: !student, canManage: !student, isApproved: true };
  else if (path === "/api/admin/jokbo/events/ev1/items/mr_6_2022_14/fix") {
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    sent.push({ method: init?.method ?? "GET", path, body });
    result = init?.method === "DELETE" ? { item: { ...item, id: "mr_6_2022_14" } } : { clearedMarks: 3, item: {
      ...item, id: "mr_6_2022_14", stem: body.stem, choices: body.choices, answers: body.answers, originalAnswers: [5],
      verification: "corrected", correctionNote: body.note, siteFixed: true,
      explanation: { ...item.explanation!, text: body.explanation.text, choiceNotes: body.explanation.choiceNotes, caution: body.explanation.caution || undefined, answerCheck: "agree" } } };
  } else throw new Error(`Unexpected API ${path}`);
  return new Response(JSON.stringify(result), { status: 200, headers: { "Content-Type": "application/json" } });
};

const results: string[] = [];
const check = (value: unknown, message: string) => {
  if (!value) { results.push(`FAIL ${message}`); throw new Error(message); }
  results.push(`PASS ${message}`);
};
const path = fixPathOf("/api/jokbo/events/ev1/items/mr_6_2022_14/memo");
// 풀이 카드처럼 문제 묶음과 답 묶음을 따로 그린다.
createRoot(document.getElementById("root")!).render(<div className="quiz-card bank-card jokbo-card" style={{ maxWidth: 760, margin: "0 auto" }}>
  <div className="jokbo-block is-question"><JokboBody part="question" item={item} picked={[2]} revealed verdict="wrong" fixPath={path} /></div>
  <div className="jokbo-block is-answer"><JokboBody part="answer" item={item} picked={[2]} revealed verdict="wrong" fixPath={path} /></div>
</div>);

const wait = (ms: number) => new Promise(r => setTimeout(r, ms));
const $ = <T extends Element>(q: string) => document.querySelector<T>(q);
function type(el: HTMLInputElement | HTMLTextAreaElement, value: string) {
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}
(async () => {
  try {
    await wait(400);
    check(path === "/api/admin/jokbo/events/ev1/items/mr_6_2022_14/fix", "교정 주소는 메모 주소에서");
    const open = $<HTMLButtonElement>(".jokbo-fix-open");
    if (student) {
      check(!open, "학생에게는 「문항 수정」이 없다");
      results.push("ALL PASS"); return;
    }
    check(open, "관리자에게 답 아래 「문항 수정」");
    check(document.querySelectorAll(".jokbo-fix-open").length === 1, "문제 묶음에는 단추가 없다");
    open!.click(); await wait(50);
    const form = $(".jokbo-fix")!;
    const keys = [...form.querySelectorAll<HTMLInputElement>(".jokbo-fix-key input")];
    check(keys.length === 5 && keys[4].checked && !keys[1].checked, "정답 표시는 지금 답(5)");
    const save = [...form.querySelectorAll<HTMLButtonElement>(".jokbo-fix-actions button")].at(-1)!;
    check(save.disabled, "사유 없이는 저장 못 한다");
    const reset = form.querySelector<HTMLInputElement>(".jokbo-fix-reset input")!;
    check(!reset.checked, "답을 안 바꾸면 기록 지우기는 꺼져 있다");
    keys[4].click(); keys[1].click(); await wait(30);
    check(reset.checked, "답을 바꾸면 기록 지우기가 켜진다");
    let hit = 0;
    const onKey = () => { hit += 1; };
    window.addEventListener("keydown", onKey);
    form.querySelector("textarea")!.dispatchEvent(new KeyboardEvent("keydown", { key: "2", bubbles: true }));
    window.removeEventListener("keydown", onKey);
    check(hit === 0, "폼 안의 키 입력은 풀이 단축키로 안 간다");
    type(form.querySelector<HTMLInputElement>('input[aria-label="선지 2"]')!, "코호트 내 환자-대조군 연구");
    type(form.querySelector<HTMLTextAreaElement>('textarea[aria-label="선지 2 해설"]')!, "정답. 코호트 안에서 뽑았다.");
    type(form.querySelector<HTMLInputElement>('input[maxlength="500"]')!, "답안지 오기");
    await wait(30);
    check(!save.disabled, "사유를 쓰면 저장할 수 있다");
    save.click(); await wait(200);
    const put = sent[0];
    check(put && put.method === "PUT" && put.body.note === "답안지 오기" && JSON.stringify(put.body.answers) === "[2]" && put.body.resetMarks === true
      && put.body.choices.length === 5 && put.body.explanation.choiceNotes[1] === "정답. 코호트 안에서 뽑았다." && !("sharedPrompt" in put.body),
      `PUT 한 번, 지금 값 전부 (${JSON.stringify(put?.body).slice(0, 120)})`);
    check(!$(".jokbo-fix"), "저장하면 폼이 닫힌다");
    const options = [...document.querySelectorAll(".is-question .bank-option")];
    check(options[1].textContent === "2코호트 내 환자-대조군 연구" && options[1].classList.contains("is-correct") && options[4].classList.contains("is-missed") === false,
      `문제 묶음도 고친 문항으로 (${options[1].textContent} / ${options[1].className})`);
    check($(".is-answer .jokbo-verdict")!.textContent!.includes("정답 2"), "답 묶음의 정답 2");
    check($(".jokbo-correction")!.textContent === "교정: 답안지 오기 (원래 답안지 답 5)", `교정 줄 (${$(".jokbo-correction")!.textContent})`);
    $<HTMLButtonElement>(".jokbo-fix-open")!.click(); await wait(50);
    const undo = [...document.querySelectorAll<HTMLButtonElement>(".jokbo-fix-actions button")].find(b => b.textContent === "교정 되돌리기");
    check(undo, "고친 문항에는 「교정 되돌리기」");
    if (new URLSearchParams(location.search).has("stay")) { results.push("ALL PASS (폼 열어 둠)"); return; }
    undo!.click(); await wait(200);
    check(sent[1]?.method === "DELETE" && $(".is-answer .jokbo-verdict")!.textContent!.includes("정답 5") && !$(".jokbo-correction"), "되돌리면 원문");
    results.push("ALL PASS");
  } finally {
    document.getElementById("results")!.textContent = results.join("\n");
  }
})();
