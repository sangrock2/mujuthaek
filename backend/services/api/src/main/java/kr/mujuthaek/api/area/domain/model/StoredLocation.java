package kr.mujuthaek.api.area.domain.model;

import kr.mujuthaek.api.area.domain.geocode.*;
import java.util.UUID;

// area.notice_locations에 저장된 공고 위치 한 줄
// @param locationId area 위치 ID (API의 siteId)
// @param coordinate 좌표가 없으면(FAILED) null
// @param failReason FAILED일 때만
public record StoredLocation(
    UUID locationId,
    UUID noticeId,
    String noticeLocationId,
    int noticeVersion,
    String addressText,
    String bjdCodeGiven,
    GeocodeStatus status,
    GeocodeFailure failReason,
    Coordinate coordinate
) {}
