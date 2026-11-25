import pytest

from crawler.engine.classify import classify
from scrap_core.enums import AnnouncementKind

S, G = AnnouncementKind.SUPPORT, AnnouncementKind.GENERAL


@pytest.mark.parametrize(
    ("title", "notice_board", "kind"),
    [
        # 지원사업
        ("2026년 수출바우처 사업 참여기업 모집 공고", True, S),
        ("2026년 청년일자리 채용 지원사업 참여기업 모집", False, S),
        ("소상공인 정책자금 융자 지원 안내", True, S),
        ("중소기업 기술개발(R&D) 과제 공고", False, S),
        ("스마트공장 구축 지원사업 추가 모집", False, S),
        ("창업도약패키지 예비창업자 모집", False, S),
        ("해외 전시회 참가 지원 공고", False, S),
        ("2026 글로벌 수출 상담회 참가기업 모집", True, S),
        ("농업인 보조금 신청 안내", True, S),
        ("예비 사회적기업 지정 신청 안내", False, S),
        ("테크노파크 입주기업 모집", False, S),
        ("지역특화산업 육성사업 공고", True, S),
        ("2026년도 사업화 지원 프로그램 안내", False, S),
        ("벤처기업 확인 제도 설명회 개최", False, S),
        ("특허 공모전 개최 안내", True, S),
        # 일반공고
        ("공시송달 공고(○○○)", True, G),
        ("○○ 도시관리계획(용도지역) 결정(변경) 고시", True, G),
        ("2026년 창업지원사업 최종 선정결과 안내", False, G),
        ("○○공사 시설물 유지보수 입찰 공고", False, G),
        ("기간제 근로자 채용 공고", True, G),
        ("행정예고 - ○○ 조례 일부개정", True, G),
        ("지방세 체납자 명단 공개", True, G),
        ("○○구 지구단위계획 열람공고", True, G),
        ("2026년 7월 정기 인사발령", True, G),
        ("서류전형 합격자 발표", False, G),
        ("시설 정기 점검에 따른 홈페이지 서비스 중단", False, G),
        ("○○ 축제 개최 안내", True, G),
        ("[경기도일자리재단] 자동차산업 맞춤형 채용지원 사업 참여자 모집공고", False, S),
        ("용역 제안서 평가위원(후보자) 모집 공고", False, G),
        ("두산동 통장모집 공고", True, G),
        ("주민자치회 위원 공개모집 공고", False, G),
        ("(사)○○산학융합원 원장초빙 공고", False, G),
        ("구내식당 11월 식단표 알림", False, G),
        # 키워드 없음 → 게시판 성격으로 기본값
        ("○○동 행정복지센터 이전 안내", True, G),
        ("2026년 제3차 ○○ 프로그램 안내", False, S),
    ],
)
def test_classify(title, notice_board, kind):
    got, reason = classify(title, is_notice_board=notice_board)
    assert got is kind, f"{title} → {got} ({reason})"


def test_reason_is_matched_keyword():
    assert classify("공시송달 공고", is_notice_board=False) == (G, "공시송달")
    assert classify("○○ 이전 안내", is_notice_board=True) == (G, None)
