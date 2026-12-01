package kr.mujuthaek.api.user.domain;

import jakarta.persistence.*;
import java.time.*;
import java.util.UUID;

@Entity
@Table(schema = "account", name = "application_preparation_tasks")
public class ApplicationPreparationTask {

  @Id private UUID id;

  private UUID preparationId;
  private String title;
  private LocalDate dueOn;
  private boolean done;
  private Instant createdAt;
  private Instant updatedAt;

  protected ApplicationPreparationTask() {}

  public ApplicationPreparationTask(UUID id, UUID preparationId, String title, LocalDate dueOn, Instant now) {
    this.id = id;
    this.preparationId = preparationId;
    this.title = title;
    this.dueOn = dueOn;
    this.createdAt = now;
    this.updatedAt = now;
  }
}
