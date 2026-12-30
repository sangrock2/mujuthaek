package kr.mujuthaek.api.common.cache;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Clock;
import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class RecentCacheTest {

  @Test
  void clearingDuringFirstLoadIsolatesTheOldSnapshot() throws Exception {
    var started = new CountDownLatch(1);
    var resume = new CountDownLatch(1);
    var pending = new AtomicInteger(7);
    var cache = new RecentCache<String, Integer>(Duration.ofMinutes(1), Clock.systemUTC(), key -> {
        int count = pending.get();

        if (count == 7) {
          started.countDown();

          try {
            assertTrue(resume.await(5, TimeUnit.SECONDS));
          } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new AssertionError(e);
          }
        }

        return count;
    });

    try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
      var old = executor.submit(() -> cache.get("pending"));

      try {
        assertTrue(started.await(5, TimeUnit.SECONDS));
        pending.set(6);
        cache.clear();
        assertEquals(6, cache.get("pending").intValue());
      } finally {
        resume.countDown();
      }

      assertEquals(7, old.get(5, TimeUnit.SECONDS).intValue());
      assertEquals(6, cache.get("pending").intValue());
    }
  }
}
