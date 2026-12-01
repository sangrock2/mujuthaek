package kr.mujuthaek.api.notice.controller;

import java.time.LocalDate;
import java.util.*;
import kr.mujuthaek.api.common.dto.response.CursorPageResponse;
import kr.mujuthaek.api.notice.controller.spec.NoticeApiSpec;
import kr.mujuthaek.api.notice.dto.request.NoticeListFilter;
import kr.mujuthaek.api.notice.dto.response.*;
import kr.mujuthaek.api.notice.service.NoticeQueryService;
import lombok.*;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

// 누구나 보는 공고 API (설명은 {@link NoticeApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/v1/notices")
class NoticeController implements NoticeApiSpec {

  private final NoticeQueryService notices;

  @Override
  @GetMapping
  public CursorPageResponse<NoticeSummaryResponse> list(
      @RequestParam(required = false) String field,
      @RequestParam(required = false) List<String> regionCodes,
      @RequestParam(required = false) String tenure,
      @RequestParam(required = false) List<String> noticeTypes,
      @RequestParam(required = false) List<String> providers,
      @RequestParam(required = false) List<String> statuses,
      @RequestParam(required = false) String sort,
      @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate applyEndFrom,
      @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate applyEndTo,
      @RequestParam(required = false) String cursor,
      @RequestParam(required = false) Integer size
  ) {
    var filter = new NoticeListFilter(
        field,
        regionCodes,
        tenure,
        noticeTypes,
        providers,
        statuses,
        sort,
        applyEndFrom,
        applyEndTo
    );

    return notices.list(filter, cursor, size);
  }

  @Override
  @GetMapping("/map")
  public NoticeMapResponse map(
      @RequestParam double swLat,
      @RequestParam double swLng,
      @RequestParam double neLat,
      @RequestParam double neLng,
      @RequestParam(required = false) Integer zoom,
      @RequestParam(required = false) String tenure,
      @RequestParam(required = false) List<String> noticeTypes,
      @RequestParam(required = false) List<String> providers,
      @RequestParam(required = false) List<String> statuses
  ) {
    return notices.map(swLat, swLng, neLat, neLng, zoom, tenure, noticeTypes, providers, statuses);
  }

  @Override
  @GetMapping("/{id}")
  public NoticeDetailResponse detail(@PathVariable UUID id) {
    return notices.detail(id);
  }

  @Override
  @GetMapping("/{id}/units")
  public CursorPageResponse<NoticeUnitResponse> units(@PathVariable UUID id, @RequestParam(required = false) String siteId, @RequestParam(required = false) String cursor, @RequestParam(required = false) Integer size) {
    return notices.units(id, siteId, cursor, size);
  }

  @Override
  @GetMapping("/{id}/versions")
  public List<NoticeVersionResponse> versions(@PathVariable UUID id) {
    return notices.versions(id);
  }
}
