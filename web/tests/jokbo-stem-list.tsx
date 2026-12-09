/** 족보 본문의 가·나·다 보기를 한 줄씩(2026-12-09-jokbo-stem-list). 화면 확인용 고정물 — 본문 나누기 규칙은 jokbo-stem-list.test.cjs. */
import React from "react";
import { createRoot } from "react-dom/client";
import "../src/styles/base.css";
import "../src/lecture/prequiz.css";
import "../src/jokbo/jokbo.css";
import { JokboBody } from "../src/jokbo/JokboBody";
import type { JokboItem } from "../src/types/jokbo";

const results: string[] = [];
const check = (value: unknown, message: string) => {
  if (!value) throw new Error(message);
  results.push(`PASS ${message}`);
  document.getElementById("results")!.textContent = results.join("\n");
};
const item = (id: string, stem: string): JokboItem => ({
  id, setId: "S", year: 2025, yearLabel: "2025", number: 1, stem,
  choices: ["가, 나", "나, 다", "다, 라", "마, 바", "사, 아"], answers: [4], answerMode: "one_of", selectCount: 1,
  answerStatus: "key", allCorrect: false, verification: "verified", explanation: null,
});
const items = [
  item("tuskegee", "터스키기 매독 연구에 대한 다음 기술 중 틀린 것으로만 모아진 문항을 고르시오. 가. 터스키기 매독 연구는 미국 연방정부 산하 공중보건국이 시행하였다. 나. 1932 년-1972 년까지 40 년 동안 미국 남부 알라버마 주 터스키기에 사는 흑인 623 명을 대상으로 한 관찰연구이다. 다. 대상자들 대부분이 피험자라는 사실을 알지 못한 가난하고 문맹인 흑인 노동자들이었다. 라. 치료하지 않은 매독의 질병사에 대한 관찰연구를 위해 치료제가 발견된 이후에도 수년간 연구가 지속되었다. 마. 매독의 경과와 부검소견을 관찰해서 발표된 논문을 읽었던 한 의사가 연구 윤리에 대한 문제제기를 했다. 바. 1965 년 의사들로 구성된 연구윤리 회의에서 실험 중단 의견이 나왔다. 사. 1972 년 이 연구가 대중에게 알려지며 의학연구의 윤리성 심의 제도에 대한 여론이 높아지게 되었고, 의학연구는 반드시 IRB 의 심의와 승인을 받고 해야하게 되는 계기가 되었다. 아. 치료와 연구를 구분하고 연구윤리의 원칙을 제시한 벨몬트 보고서 발간의 역사적 계기가 되었다."),
  item("groups", "A 그룹과 B 그룹 간에 틀리게 조합이 된 것을 고르시오. A 그룹: 가. 위조(Fabrication) 나. 변조(Falsification) 다. 표절(Plagiarism) B 그룹: a. 인터뷰를 하지 않고 가상의 주제에 대한 설문지를 완성 b. 연구자료의 통계적 유효성을 추가하기 위해 허구의 연구자료를 첨가 c. 연구데이터 또는 연구자료를 허위로 만들거나 기록 또는 보고"),
  item("plain", "코호트 연구의 장점으로 옳은 것은?"),
];

createRoot(document.getElementById("root")!).render(
  <section className="prequiz-learning quiz jokbo-solve">
    {items.map(it => (
      <div key={it.id} id={it.id} className="pq-card jokbo-card" style={{ marginBottom: 24 }}>
        <JokboBody item={it} picked={[]} revealed={false} />
      </div>
    ))}
  </section>,
);

setTimeout(() => {
  const t = document.getElementById("tuskegee")!;
  check(t.querySelector(".jokbo-stem")?.textContent?.endsWith("고르시오."), "물음만 본문 문단에");
  const rows = [...t.querySelectorAll(".jokbo-stem-list li")];
  check(rows.length === 8 && rows[0].querySelector("b")?.textContent === "가." && rows[7].querySelector("b")?.textContent === "아.", "가~아 여덟 줄");
  const g = document.getElementById("groups")!;
  check(g.querySelector(".jokbo-stem-list li.has-head em")?.textContent === "B 그룹:", "B 그룹 제목이 둘째 묶음 위에");
  const p = document.getElementById("plain")!;
  check(!p.querySelector(".jokbo-stem-list") && p.querySelector(".jokbo-stem")?.textContent === "코호트 연구의 장점으로 옳은 것은?", "보기 없는 본문은 그대로");
  results.push("ALL PASS");
  document.getElementById("results")!.textContent = results.join("\n");
}, 100);
