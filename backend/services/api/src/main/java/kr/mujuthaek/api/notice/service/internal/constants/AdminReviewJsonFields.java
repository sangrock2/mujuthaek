package kr.mujuthaek.api.notice.service.internal.constants;

import java.util.List;

public final class AdminReviewJsonFields {

  public static final String ITEMS_KEY = "items";
  public static final String JOB_ID_KEY = "jobId";
  public static final String JOB_STATUS_KEY = "jobStatus";
  public static final String REVIEW_STATUS_KEY = "reviewStatus";
  public static final String QUEUED_AT_KEY = "queuedAt";
  public static final String SOURCE_CODE_KEY = "sourceCode";
  public static final String SOURCE_TITLE_KEY = "sourceTitle";
  public static final String RAW_VERSION_KEY = "rawVersion";
  public static final String RAW_EVENT_KEY = "rawEvent";
  public static final String DECIDED_AT_KEY = "decidedAt";
  public static final String DECIDED_BY_KEY = "decidedBy";
  public static final String EDITED_KEY = "edited";
  public static final String EDITS_KEY = "edits";
  public static final String REASONS_KEY = "reasons";
  public static final String TITLE_KEY = "title";
  public static final String CODE_KEY = "code";
  public static final String DESCRIPTION_KEY = "description";
  public static final String TARGET_KEY = "target";
  public static final String PATH_KEY = "path";

  public static final List<String> LABEL_KEYS = List.of("name", "rawLabel", TITLE_KEY, "label", DESCRIPTION_KEY, "originalText", "id");

  private AdminReviewJsonFields() {}
}
