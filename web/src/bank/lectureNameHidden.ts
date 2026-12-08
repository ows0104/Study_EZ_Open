import { useFlagPreference } from '../preferences';

/**
 * 모아풀기 「강의명 숨기기」(docs/changes/2026-11-24-hide-lecture-names, 사용자 「강의명 자체가 힌트인 문제가 많아서」).
 * 복습퀴즈·족보 모아풀기가 같은 값을 쓴다. 처음은 꺼짐(강의명 보임)이고 계정마다 남는다(2026-12-08-account-switches).
 */
const KEY = 'studyez:mix-hide-lecture';

export const useLectureNameHidden = () => useFlagPreference(KEY, false, 'on', 'off');
