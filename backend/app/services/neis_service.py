"""
NEIS(교육부 나이스 오픈 API) 학교 검색 서비스.
API 키가 없으면 더미 데이터를 반환해 개발을 계속할 수 있게 한다.
sample key 사용 시 pSize 최대 5 고정 (NEIS 정책).
"""
import logging

import httpx
from typing import Optional

from app.core.config import settings
from app.schemas.school import SchoolSearchResult

SCHOOL_TYPE_MAP = {
    "초등학교": "elementary",
    "중학교": "middle",
    "고등학교": "high",
}

SCHOOL_TYPE_KR = {v: k for k, v in SCHOOL_TYPE_MAP.items()}

logger = logging.getLogger(__name__)

NEIS_ENDPOINT = "https://open.neis.go.kr/hub/schoolInfo"

NEIS_CODE_TO_REGION = {
    "B10": "서울특별시", "C10": "부산광역시", "D10": "대구광역시",
    "E10": "인천광역시", "F10": "광주광역시", "G10": "대전광역시",
    "H10": "울산광역시", "I10": "세종특별자치시", "J10": "경기도",
    "K10": "강원특별자치도", "M10": "충청북도", "N10": "충청남도",
    "P10": "전북특별자치도", "Q10": "전라남도", "R10": "경상북도",
    "S10": "경상남도", "T10": "제주특별자치도",
}

# 주요 구/군 → 시도 NEIS 코드 (지역명 검색 시 사용)
_DISTRICT_TO_NEIS_CODE: dict[str, str] = {
    # 서울
    "강남구": "B10", "강동구": "B10", "강북구": "B10", "강서구": "B10",
    "관악구": "B10", "광진구": "B10", "구로구": "B10", "금천구": "B10",
    "노원구": "B10", "도봉구": "B10", "동대문구": "B10", "동작구": "B10",
    "마포구": "B10", "서대문구": "B10", "서초구": "B10", "성동구": "B10",
    "성북구": "B10", "송파구": "B10", "양천구": "B10", "영등포구": "B10",
    "용산구": "B10", "은평구": "B10", "종로구": "B10", "중구": "B10", "중랑구": "B10",
    # 경기
    "수원시": "J10", "성남시": "J10", "고양시": "J10", "용인시": "J10",
    "부천시": "J10", "안산시": "J10", "안양시": "J10", "남양주시": "J10",
    "화성시": "J10", "평택시": "J10", "의정부시": "J10", "시흥시": "J10",
    "파주시": "J10", "광명시": "J10", "김포시": "J10", "군포시": "J10",
    "이천시": "J10", "양주시": "J10", "오산시": "J10", "구리시": "J10",
    # 부산
    "해운대구": "C10", "부산진구": "C10", "동래구": "C10", "남구": "C10",
    "북구": "C10", "강서구 ": "C10", "수영구": "C10", "사상구": "C10",
    # 인천
    "연수구": "E10", "남동구": "E10", "부평구": "E10", "계양구": "E10",
    "미추홀구": "E10", "서구": "E10", "동구": "E10",
    # 대구
    "달서구": "D10", "수성구": "D10", "북구 ": "D10", "동구 ": "D10",
}

# 지역명 쿼리로 판단하는 접미사
_REGION_SUFFIXES = ("구", "군", "시", "동", "읍", "면")


def _is_region_query(q: str) -> bool:
    """검색어가 지역명(구/군/시 등)인지 판단."""
    return any(q.endswith(s) for s in _REGION_SUFFIXES) and len(q) <= 6


def _extract_district(address: str) -> str:
    """NEIS ORG_RDNMA 주소에서 지역 단위를 추출.

    특별시/광역시/특별자치시 → 구 단위   "서울특별시 강남구 ..." → "강남구"
    도/특별자치도           → 시/군 단위 "경기도 안양시 ..."    → "안양시"
    세종특별자치시          → 시 자체     "세종특별자치시 ..."    → "세종특별자치시"
    """
    parts = address.split()
    if not parts:
        return address
    province = parts[0]
    if len(parts) < 2:
        return province

    second = parts[1]
    # 특별시/광역시/특별자치시: 두 번째 토큰이 구 단위
    if any(province.endswith(s) for s in ("특별시", "광역시", "특별자치시")):
        return second  # e.g. "강남구", "해운대구"
    # 도/특별자치도: 두 번째 토큰이 시/군 단위
    if any(province.endswith(s) for s in ("도", "특별자치도")):
        if any(second.endswith(s) for s in ("시", "군")):
            return second  # e.g. "안양시", "가평군", "제주시"
    return province


async def search_schools(
    keyword: Optional[str] = None,
    region_code: Optional[str] = None,
    school_type: Optional[str] = None,
    q: Optional[str] = None,
) -> list[SchoolSearchResult]:
    """통합 학교 검색.

    q 파라미터 우선. q가 지역명이면 region_code를 자동 추론 후 주소 필터 적용.
    """
    district_filter: Optional[str] = None

    if q:
        if _is_region_query(q):
            # 지역명 검색: NEIS 코드 추론 → 주소 필터
            district_filter = q
            inferred_code = _DISTRICT_TO_NEIS_CODE.get(q)
            if inferred_code and not region_code:
                region_code = inferred_code
            keyword = None  # 학교명 필터 해제
        else:
            keyword = q  # 학교명 검색으로 처리

    if not settings.NEIS_API_KEY:
        return _dummy_schools(keyword, region_code, school_type, district_filter)

    is_sample = settings.NEIS_API_KEY.lower() == "sample"
    p_size = 5 if is_sample else 1000

    base_params: dict = {
        "KEY": settings.NEIS_API_KEY,
        "Type": "json",
        "pSize": p_size,
    }
    if keyword:
        base_params["SCHUL_NM"] = keyword
    if region_code:
        base_params["ATPT_OFCDC_SC_CODE"] = region_code
    if school_type and school_type in SCHOOL_TYPE_KR:
        base_params["SCHUL_KND_SC_NM"] = SCHOOL_TYPE_KR[school_type]

    all_rows: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            page = 1
            while True:
                params = {**base_params, "pIndex": page}
                resp = await client.get(NEIS_ENDPOINT, params=params)
                resp.raise_for_status()
                data = resp.json()
                if "RESULT" in data:
                    break
                rows = (
                    data.get("schoolInfo", [{}])[1].get("row", [])
                    if "schoolInfo" in data and len(data["schoolInfo"]) > 1
                    else []
                )
                all_rows.extend(rows)
                if len(rows) < p_size:
                    break
                page += 1
                if page > 10:
                    break
    except Exception as exc:
        # 실키 환경에서 가짜 학교(더미)를 돌려주면 잘못된 데이터가 노출되므로 빈 결과로 처리
        logger.warning(
            "NEIS 학교 검색 실패: %s (keyword=%r, region_code=%r, school_type=%r, district=%r)",
            type(exc).__name__, keyword, region_code, school_type, district_filter,
        )
        return []

    results = []
    for row in all_rows:
        school_type_kr = row.get("SCHUL_KND_SC_NM") or ""
        st = SCHOOL_TYPE_MAP.get(school_type_kr)
        if not st:
            continue
        # NEIS가 필드를 null로 주면 pydantic 검증 오류(500)가 나므로 빈 문자열로 정규화
        address = row.get("ORG_RDNMA") or ""
        code = row.get("SD_SCHUL_CODE") or ""
        name = row.get("SCHUL_NM") or ""
        if not code or not name:
            continue
        if district_filter and district_filter not in address:
            continue
        results.append(SchoolSearchResult(
            school_code=code,
            school_name=name,
            school_type=st,
            address=address,
            region=_extract_district(address),
        ))
    return results


NEIS_ACADEMY_ENDPOINT = "https://open.neis.go.kr/hub/acaInsTiInfo"

# 지역명 → 시도교육청코드 (acaInsTiInfo 필수 파라미터)
_REGION_TO_EDU_CODE: dict[str, str] = {
    "서울": "B10", "서울특별시": "B10",
    "부산": "C10", "부산광역시": "C10",
    "대구": "D10", "대구광역시": "D10",
    "인천": "E10", "인천광역시": "E10",
    "광주": "F10", "광주광역시": "F10",
    "대전": "G10", "대전광역시": "G10",
    "울산": "H10", "울산광역시": "H10",
    "세종": "I10", "세종특별자치시": "I10",
    "경기": "J10", "경기도": "J10",
    "강원": "K10", "강원특별자치도": "K10",
    "충북": "M10", "충청북도": "M10",
    "충남": "N10", "충청남도": "N10",
    "전북": "P10", "전북특별자치도": "P10",
    "전남": "Q10", "전라남도": "Q10",
    "경북": "R10", "경상북도": "R10",
    "경남": "S10", "경상남도": "S10",
    "제주": "T10", "제주특별자치도": "T10",
}

# 구/군 → 시도 코드 (구 단위 지역 입력 시)
for _district, _code in list(_DISTRICT_TO_NEIS_CODE.items()):
    _REGION_TO_EDU_CODE[_district] = _code


def _infer_edu_code(region: str) -> str | None:
    """지역명에서 시도교육청코드를 추론."""
    if region in _REGION_TO_EDU_CODE:
        return _REGION_TO_EDU_CODE[region]
    for key, code in _REGION_TO_EDU_CODE.items():
        if key in region or region in key:
            return code
    return None


async def search_academies(
    name: str | None = None,
    region: str | None = None,
    subject: str | None = None,
) -> list[dict]:
    """NEIS acaInsTiInfo API로 학원 검색.

    이름 검색 시: 시도코드 없이 전국 조회 (ATPT_OFCDC_SC_CODE 생략).
    지역 검색 시: region에서 시도코드 자동 추론.
    """
    if not settings.NEIS_API_KEY:
        return _dummy_academies(name, region, subject)

    base_params: dict = {
        "KEY": settings.NEIS_API_KEY,
        "Type": "json",
        "pSize": 1000,
    }

    if name:
        base_params["ACA_NM"] = name
    else:
        edu_code = _infer_edu_code(region or "") or "B10"
        base_params["ATPT_OFCDC_SC_CODE"] = edu_code

    if region and any(region.endswith(s) for s in ("구", "군", "시")):
        base_params["ADMST_ZONE_NM"] = region
    if subject:
        base_params["LE_ORD_NM"] = subject

    all_rows: list[dict] = []
    page = 1
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            while True:
                params = {**base_params, "pIndex": page}
                resp = await client.get(NEIS_ACADEMY_ENDPOINT, params=params)
                resp.raise_for_status()
                data = resp.json()
                if "RESULT" in data:
                    break
                rows = (
                    data.get("acaInsTiInfo", [{}])[1].get("row", [])
                    if "acaInsTiInfo" in data and len(data["acaInsTiInfo"]) > 1
                    else []
                )
                all_rows.extend(rows)
                # 결과가 pSize 미만이면 마지막 페이지
                if len(rows) < 1000:
                    break
                page += 1
                if page > 5:  # 최대 5페이지(5000건) 제한
                    break
    except Exception:
        return _dummy_academies(name, region, subject)

    results = []
    for row in all_rows:
        results.append({
            "neis_academy_code": row.get("ACA_INSTI_SC_CODE"),
            "name": row.get("ACA_NM", ""),
            "region": row.get("ADMST_ZONE_NM", ""),
            "address": row.get("FA_RDNMA", ""),
            "phone": row.get("ACA_PONE_NO", ""),
            "subjects": [s.strip() for s in (row.get("LE_ORD_NM") or "").split(",") if s.strip()],
            "school_type": row.get("REALM_SC_NM", ""),
        })
    return results


def _dummy_academies(name: str | None, region: str | None, subject: str | None) -> list[dict]:
    """NEIS API 키 없을 때 개발용 더미 학원 데이터."""
    region_label = region or "강남구"
    prefix = name or region_label
    subjects_list = [subject] if subject else ["수학", "영어"]
    import hashlib
    key_base = f"{prefix}_{region_label}_{','.join(subjects_list)}"
    return [
        {
            "neis_academy_code": hashlib.md5(f"{key_base}_{i}".encode()).hexdigest()[:12],
            "name": f"{prefix}학원{i}",
            "region": region_label,
            "address": f"서울특별시 {region_label} 테헤란로 {i * 10}",
            "phone": f"02-{i:04d}-{i * 11:04d}",
            "subjects": subjects_list,
            "school_type": "보습학원",
        }
        for i in range(1, 6)
    ]


def _dummy_schools(
    keyword: Optional[str],
    region_code: Optional[str],
    school_type: Optional[str],
    district_filter: Optional[str] = None,
) -> list[SchoolSearchResult]:
    """NEIS API 키 없을 때 개발용 더미 데이터."""
    region_label = NEIS_CODE_TO_REGION.get(region_code or "", "서울특별시")
    district = district_filter or (region_label[:3] if not keyword else "")
    prefix = keyword or district or region_label[:2]

    types = [school_type] if school_type in SCHOOL_TYPE_KR else ["elementary", "middle", "high"]
    results = []
    for t in types:
        type_kr = SCHOOL_TYPE_KR[t]
        count = 8 if not keyword else 3
        for i in range(1, count + 1):
            addr = f"{region_label} {district or '중구'} 테헤란로 {i * 10}"
            results.append(SchoolSearchResult(
                school_code=f"DUMMY{t[:3].upper()}{i:03d}",
                school_name=f"{prefix}{i}{type_kr}",
                school_type=t,
                address=addr,
                region=district or region_label[:3],
            ))
    return results
