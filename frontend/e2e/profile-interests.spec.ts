import { expect, test } from "@playwright/test";

test("금액 형식이 잘못되면 조건을 저장하지 않고 원 단위까지 허용한다", async ({ page }) => {
  await page.goto("/profile?step=2&next=/homes");
  const income = page.getByRole("textbox", { name: /연소득/ });
  const next = page.getByRole("button", { name: "다음", exact: true });
  await income.fill("-100");
  await next.click();
  await expect(income).toHaveAttribute("aria-invalid", "true");
  await page.getByRole("button", { name: /주택 · 생활권/ }).click();
  await expect(income).toBeVisible();
  await income.fill("3,200.5");
  await next.click();
  const cash = page.getByRole("textbox", { name: /지금 쓸 수 있는 돈/ });
  const submit = page.getByRole("button", { name: "확인하기", exact: true });
  await cash.fill("1.23456");
  await submit.click();
  await expect(cash).toHaveAttribute("aria-invalid", "true");
  await cash.fill("1.2345");
  await submit.click();
  await expect(page).toHaveURL(/\/homes$/);
});

test("관심 조건을 읽지 못하면 저장을 막고 재조회한 기존 설정을 보존한다", async ({ page }) => {
  await page.route("**/api/users/me", (route) =>
    route.fulfill({
      json: {
        id: "interests-member",
        nickname: "관심 조건 테스트",
        role: "USER",
        providers: ["GOOGLE"],
        email: null,
        termsAgreed: true,
      },
    }),
  );
  let unavailable = true;
  let writes = 0;
  const existing = {
    regionCodes: ["11000"],
    includeNationwide: false,
    noticeTypes: ["HAPPY_HOUSING"],
  };
  await page.route("**/api/users/me/interests/housing", async (route) => {
    if (route.request().method() === "PUT") {
      writes++;
      expect(route.request().postDataJSON()).toEqual(existing);
    }

    if (unavailable) {
      await route.fulfill({ status: 500, json: {} });
      return;
    }

    await route.fulfill({ json: { saved: true, ...existing } });
  });
  await page.goto("/me/interests");
  const housing = page.getByRole("region", { name: "주거 공고", exact: true });
  await expect(housing.getByRole("alert")).toContainText("관심 조건을 불러오지 못했어요");
  await expect(housing.getByRole("button", { name: /저장/ })).toHaveCount(0);
  expect(writes).toBe(0);
  unavailable = false;
  await housing.getByRole("button", { name: "다시 불러오기" }).click();
  await expect(housing.getByRole("button", { name: "행복주택" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await housing.getByRole("button", { name: "바꾼 내용 저장" }).click();
  await expect(housing.getByRole("status")).toHaveText("저장했어요");
  expect(writes).toBe(1);
});
