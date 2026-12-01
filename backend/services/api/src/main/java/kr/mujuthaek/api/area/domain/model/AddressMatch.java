package kr.mujuthaek.api.area.domain.model;

import kr.mujuthaek.api.area.domain.geocode.AddressMatchMethod;
// 도로명주소 사전(area.address_points)에서 찾은 주소 하나
// @param addressId 도로명주소관리번호 26자리
// @param bjdCode 법정동코드 10자리
// @param roadName 사전의 도로명 (오타로 찾았으면 받은 이름이 아니라 고친 이름)
// @param method 찾은 방법 (area.notice_locations.method와 같은 값)
public record AddressMatch(
    String addressId,
    String bjdCode,
    String roadName,
    int underground,
    int bldgMain,
    int bldgSub,
    double lat,
    double lng,
    AddressMatchMethod method
) {
}
