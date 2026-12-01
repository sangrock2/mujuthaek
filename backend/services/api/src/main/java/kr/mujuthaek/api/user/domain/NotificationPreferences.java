package kr.mujuthaek.api.user.domain;

import jakarta.persistence.*;
import java.util.UUID;

@Entity
@Table(schema = "account", name = "notification_settings")
public class NotificationPreferences {

  @Id private UUID userId;

  private boolean newNotice;
  private boolean newSupport;
  private boolean deadline;
  private boolean correction;
  private boolean followUp;
  private boolean quietEnabled;

  protected NotificationPreferences() {}
}
