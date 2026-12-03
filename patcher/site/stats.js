// 사용자 통계(마스터 12-03 — 「배포페이지 페이지뷰, 웹패치 회수, xdelta bps다운로드 수, 제보 클릭」).
// GoatCounter(쿠키 없음)로 센다. 계정 주소는 site.json `analytics.goatcounter` 하나 — 비어 있으면 build_site 가
// 이 파일을 아예 안 넣는다(외부 요청 0 그대로). 「외부 요청 0」은 패치 자체(원본·결과 파일)에만 걸린 규칙이다
// — 마스터 12-03 「외부요청 0 규칙은 한글패치작업에 한해서야」. 파일 이름·내용은 어디로도 안 보낸다.
//
// 세는 것: 페이지뷰(자동) · 이벤트 넷 — dl/<게임>/<파일>(xdelta·BPS 단추) · report/<게임>(제보 단추) ·
// webpatch/<게임>/<판>(브라우저 패치 끝) · fixpatch/<게임>(fix 트랙 폴더 패치 끝). 이벤트는 window.edStat(이름).
(function () {
  "use strict";
  var GC = "@GOATCOUNTER@";
  var game = (location.pathname.match(/\/([^/]+)\/(?:index\.html)?$/) || [])[1] || "index";
  var queue = [];
  window.edStat = function (name) {
    var gc = window.goatcounter;
    if (gc && gc.count) gc.count({ path: name, title: name, event: true });
    else queue.push(name); // 스크립트가 아직 안 왔으면 모아 두었다 보낸다
  };
  var s = document.createElement("script");
  s.async = true;
  s.src = "https://gc.zgo.at/count.js";
  s.setAttribute("data-goatcounter", GC);
  s.onload = function () { var q = queue; queue = []; q.forEach(window.edStat); };
  document.head.appendChild(s);
  // 단추는 그려진 뒤에 생기니 문서에서 한 번에 받는다(템플릿마다 심지 않는다)
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a");
    if (!a) return;
    if (a.id === "report-link") window.edStat("report/" + game);
    else if (a.hasAttribute("download")) window.edStat("dl/" + game + "/" + (a.getAttribute("href") || "").split("/").pop());
  }, true);
})();
