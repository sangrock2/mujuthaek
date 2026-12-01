package kr.mujuthaek.api.notice.controller;

import jakarta.servlet.http.*;
import java.io.IOException;
import java.time.Duration;
import java.util.UUID;
import kr.mujuthaek.api.notice.controller.spec.AdminReviewFileApiSpec;
import kr.mujuthaek.api.notice.controller.support.PdfResponses;
import kr.mujuthaek.api.notice.service.internal.NoticeFileService;
import lombok.*;
import org.springframework.http.CacheControl;
import org.springframework.web.bind.annotation.*;

// 관리자 검수 작업의 원문 PDF (설명은 {@link AdminReviewFileApiSpec}). 권한은 /api/admin/reviews/** 규칙(공고 검수 권한)을 따라요
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/admin/reviews")
class AdminReviewFileController implements AdminReviewFileApiSpec {

  // 로그인한 관리자에게만 주는 응답이라 공유 캐시에 두지 않아요
  private static final CacheControl CACHE = CacheControl.maxAge(Duration.ofMinutes(10)).cachePrivate();

  private final NoticeFileService files;

  @Override
  @GetMapping("/{id}/files/{fileId}")
  public void file(@PathVariable UUID id, @PathVariable String fileId, HttpServletRequest request, HttpServletResponse response) throws IOException {
    PdfResponses.send(files, files.reviewPdf(id.toString(), fileId), request, response, CACHE);
  }
}
