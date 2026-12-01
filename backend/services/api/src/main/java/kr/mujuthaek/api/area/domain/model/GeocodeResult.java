package kr.mujuthaek.api.area.domain.model;

import kr.mujuthaek.api.area.domain.geocode.*;
// 공고 주소 하나를 좌표로 바꾼 결과. 값은 area.notice_locations의 status·method·fail_reason·bjd_code_found와 같아요(저장은 3-5)
// @param coordinate FAILED면 null
// @param bjdCodeFound 찾은 좌표의 법정동코드 (사전 주소의 법정동, 중심점이면 그 법정동). FAILED면 null
// @param sigunguCode 찾는 데 쓴 시군구 코드 5자리 (받은 법정동코드 또는 주소 이름에서). 경계 검사에 써요. 모르면 null
// @param addressId 사전 주소의 도로명주소관리번호 (OK일 때만)
// @param failReason FAILED일 때만
// @param regionMismatch 받은 법정동의 경계 밖 (실패가 아니라 표시만, notice_locations.region_mismatch)
public record GeocodeResult(
    GeocodeStatus status,
    GeocodeMethod method,
    Coordinate coordinate,
    String bjdCodeFound,
    String sigunguCode,
    String addressId,
    GeocodeFailure failReason,
    boolean regionMismatch
) {

  static GeocodeResult ok(GeocodeMethod method, AddressMatch match, String sigunguCode) {
    return new GeocodeResult(
        GeocodeStatus.OK,
        method,
        new Coordinate(match.lat(), match.lng()),
        match.bjdCode(),
        sigunguCode,
        match.addressId(),
        null,
        false
    );
  }

  public static GeocodeResult ok(AddressMatch match, String sigunguCode) {
    return ok(match.method() == AddressMatchMethod.FUZZY ? GeocodeMethod.FUZZY : GeocodeMethod.FILE, match, sigunguCode);
  }

  public static GeocodeResult bySearch(AddressMatch match, String sigunguCode) {
    return ok(GeocodeMethod.SEARCH_API, match, sigunguCode);
  }

  // 사전에 없는 새 건물을 좌표제공 API로 (주소 ID는 사전 것이 아니라 없어요)
  public static GeocodeResult byCoordApi(Coordinate point, String bjdCode, String sigunguCode) {
    return new GeocodeResult(
        GeocodeStatus.OK, GeocodeMethod.COORD_API, point, bjdCode, sigunguCode, null, null, false
    );
  }

  public static GeocodeResult approx(Coordinate point, String bjdCode, String sigunguCode) {
    return new GeocodeResult(
        GeocodeStatus.APPROX, GeocodeMethod.CENTROID, point, bjdCode, sigunguCode, null, null, false
    );
  }

  public static GeocodeResult failed(GeocodeFailure reason, String sigunguCode) {
    return new GeocodeResult(GeocodeStatus.FAILED, null, null, null, sigunguCode, null, reason, false);
  }

  // 받은 법정동 경계 밖이라고 표시한 같은 결과
  public GeocodeResult withRegionMismatch() {
    return new GeocodeResult(
        status, method, coordinate, bjdCodeFound, sigunguCode, addressId, failReason, true
    );
  }
}
