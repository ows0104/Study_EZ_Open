/** 공지 한 건(`GET /api/notices`). 고정이 먼저, 그 안에서 새 글이 먼저 온다. */
export type Notice = {
  id: number;
  title: string;
  body: string;
  pinned: boolean;
  /** 모든 학번에 보이는 공지인가. 아니면 내 학번에만 보인다. 전체 공지는 플랫폼 관리자만 쓰고 고친다. */
  everyCohort: boolean;
  createdAt: string | null;
  updatedAt: string | null;
};
