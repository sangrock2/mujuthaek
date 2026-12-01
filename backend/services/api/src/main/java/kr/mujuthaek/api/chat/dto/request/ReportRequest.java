package kr.mujuthaek.api.chat.dto.request;

import jakarta.validation.constraints.*;
import kr.mujuthaek.api.chat.domain.enums.ReportReason;

// 메시지 신고
// @param detail 기타 사유 (200자까지)
public record ReportRequest(@NotNull ReportReason reason, @Size(max = 200) String detail) {}
