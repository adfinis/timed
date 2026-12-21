import { click, fillIn, currentURL, visit, find } from "@ember/test-helpers";
import { selectChoose } from "ember-power-select/test-support";
import { authenticateSession } from "ember-simple-auth/test-support";
import { Response } from "miragejs";
import { module, test } from "qunit";
import sinon from "sinon";

import { setupApplicationTest } from "timed/tests/helpers";
import { setBreakpoint } from "timed/tests/helpers/responsive";

module("Acceptance | analysis edit", function (hooks) {
  setupApplicationTest(hooks);

  hooks.beforeEach(async function () {
    const user = this.server.create("user", { isSuperuser: true });
    this.user = user;

    await authenticateSession({ user_id: user.id });

    this.reportIntersection = this.server.create("report-intersection", {
      verified: false,
      review: true,
    });
  });

  test("can visit /analysis/edit", async function (assert) {
    await visit("/analysis/edit");

    assert.strictEqual(currentURL(), "/analysis/edit");
  });

  test("can edit", async function (assert) {
    const customer = this.server.create("customer");
    this.server.create("report-intersection", { customer });

    await visit("/analysis/edit?id=1,2,3");

    let res = {};

    this.server.post("/reports/bulk", (_, { requestBody }) => {
      res = JSON.parse(requestBody);
    });

    await fillIn("[data-test-report-comment]", "test comment 123");
    await click("[data-test-not-billable] input");
    await click("[data-test-review] input");

    await click(".btn-primary");

    const {
      data: { type, attributes, relationships },
    } = res;

    assert.strictEqual(type, "report-bulks");

    // only changed attributes were sent
    assert.deepEqual(Object.keys(attributes), [
      "comment",
      "not-billable",
      "review",
    ]);

    assert.deepEqual(Object.keys(relationships), []);

    assert.strictEqual(currentURL(), "/analysis?ordering=-date%2Cid");
  });

  test("applies the comment filter when editing all reports", async function (assert) {
    assert.expect(4);

    const comment = "customer meeting";

    setBreakpoint("md");

    this.server.create("report", {
      userId: this.user.id,
      comment,
    });

    this.server.get("/reports/intersection", (schema, request) => {
      assert.strictEqual(request.queryParams.comment, comment);

      return schema.reportIntersections.first();
    });

    this.server.post("/reports/bulk", (_, request) => {
      assert.strictEqual(request.queryParams.comment, comment);

      return new Response(204);
    });

    await visit("/analysis?editable=1&comment=customer%20meeting");
    await click("[data-test-edit-all]");

    await click("[data-test-not-billable] input");
    await click("[data-test-submit]");

    const url = new URL(currentURL(), window.location.origin);

    assert.strictEqual(url.pathname, "/analysis");
    assert.strictEqual(url.searchParams.get("comment"), comment);
  });

  test("can cancel", async function (assert) {
    await visit("/analysis/edit");

    await click("[data-test-cancel]");

    assert.strictEqual(currentURL(), "/analysis?ordering=-date%2Cid");
  });

  test("preserves the comment filter when cancelling", async function (assert) {
    await visit("/analysis/edit?comment=customer%20meeting");

    await click("[data-test-cancel]");

    assert.strictEqual(
      new URL(currentURL(), window.location.origin).searchParams.get("comment"),
      "customer meeting",
    );
  });

  test("can reset", async function (assert) {
    await visit("/analysis/edit");

    const initialValue = this.element.querySelector(
      "[data-test-report-comment]",
    ).value;

    await fillIn("[data-test-report-comment] ", "test");

    assert.dom("[data-test-report-comment]").hasValue("test");

    await click("[data-test-reset]");

    assert.dom("[data-test-report-comment]").hasValue(initialValue);
  });

  test("can not verify", async function (assert) {
    await visit("/analysis/edit");

    assert.dom("[data-test-verified] input").isDisabled();
  });

  test("cannot verify unreviewed reports", async function (assert) {
    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isDisabled();
    assert
      .dom("[data-test-verified] label")
      .hasAttribute(
        "title",
        "Please review selected reports before verifying.",
      );
  });

  test("can verify reviewed reports", async function (assert) {
    this.reportIntersection.update({ review: false });
    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isNotDisabled();
    assert.dom("[data-test-verified] label").hasAttribute("title", "");
  });

  test("cannot verify report if no reviewer or superuser", async function (assert) {
    this.reportIntersection.update({ review: false });
    const user = this.server.create("user");

    this.server.get("users/me", function () {
      return user;
    });

    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isDisabled();
    assert
      .dom("[data-test-verified] label")
      .hasAttribute(
        "title",
        "Please select yourself as 'reviewer' to verify reports.",
      );
  });

  test("cannot verify report if user is not reviewer or superuser and report needs review", async function (assert) {
    this.reportIntersection.update({ review: true });
    const user = this.server.create("user");

    this.server.get("users/me", function () {
      return user;
    });

    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isDisabled();
    assert
      .dom("[data-test-verified] label")
      .hasAttribute(
        "title",
        "Please select yourself as 'reviewer' to verify reports. Please review selected reports before verifying.",
      );
  });

  test("task-assignee reviewer can verify reports", async function (assert) {
    this.reportIntersection.update({ review: false, canVerify: true });

    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isNotDisabled();
    assert.dom("[data-test-verified] label").hasAttribute("title", "");
  });

  test("project-assignee reviewer can verify reports", async function (assert) {
    this.reportIntersection.update({ review: false, canVerify: true });

    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isNotDisabled();
    assert.dom("[data-test-verified] label").hasAttribute("title", "");
  });

  test("customer-assignee reviewer can verify reports", async function (assert) {
    this.reportIntersection.update({ review: false, canVerify: true });

    await visit("/analysis/edit?id=1,2,3");

    assert.dom("[data-test-verified] input").isNotDisabled();
    assert.dom("[data-test-verified] label").hasAttribute("title", "");
  });

  test("it shows a generic notification when getting a 400", async function (assert) {
    const notifyService = this.owner.lookup("service:notify");
    const notifyErrorFunction = sinon.spy(notifyService, "error");

    // mock endpoint to return a 400 to test error notification
    this.server.post("/reports/bulk", () => {
      return new Response(400, {}, { foo: "bar" });
    });

    // we set the name of the task to something that faker will not produce
    // otherwise this is flaky as tasks with the same name could exist (and we select them in the dropdown by name)
    const task = this.server.create("task", { name: "the task" });
    await visit(`/analysis/edit?id=${task.id}`);

    // save report to trigger notification
    await click("[data-test-submit]");

    // only one notification was shown
    assert.ok(notifyErrorFunction.calledOnce);
    // the right error message was shown in the notification (generic)
    assert.strictEqual(
      notifyErrorFunction.firstCall.args[0],
      "Error while saving the reports",
    );
  });

  test("it shows a specific notification when getting an 400 errors array", async function (assert) {
    const notifyService = this.owner.lookup("service:notify");
    const notifyErrorFunction = sinon.spy(notifyService, "error");

    // mock endpoint to return a 400 to test error notification
    this.server.post("/reports/bulk", () => {
      return new Response(
        400,
        {},
        {
          errors: [
            {
              detail: "Reports can't both be set as `review` and `verified`.",
              status: "400",
              source: { pointer: "/data" },
              code: "invalid",
            },
          ],
        },
      );
    });

    // we set the name of the task to something that faker will not produce
    // otherwise this is flaky as tasks with the same name could exist (and we select them in the dropdown by name)
    const task = this.server.create("task", { name: "the task" });

    await visit(`/analysis/edit?id=${task.id}`);

    // save report to trigger notification
    await click("[data-test-submit]");

    // only one notification was shown
    assert.ok(notifyErrorFunction.calledOnce);
    // the right error message was shown in the notification (specific)
    assert.strictEqual(
      notifyErrorFunction.firstCall.args[0],
      "Reports can't both be set as `review` and `verified`.",
    );
  });

  test("review comment validation", async function (assert) {
    const task = this.server.create("task");
    const otherTask = this.server.create("task");

    // giving this as an argument to `.create` directly doesn't work
    // this is a workaround
    otherTask.project.update({ customer: task.project.customer });

    const taskOtherCustomer = this.server.create("task");

    // sanity check
    assert.deepEqual(task.project.customer.id, otherTask.project.customer.id);
    assert.notDeepEqual(
      task.project.customer.id,
      taskOtherCustomer.project.customer.id,
    );

    this.reportIntersection.update({
      review: false,
      customer: task.project.customer,
      project: task.project,
      taskId: task.id,
    });

    await visit(`/analysis/edit?id=${task.id}`);

    // there is no validation error
    assert.dom("[data-test-review-comment] + .invalid-feedback").doesNotExist();

    // select another task (same customer, different project)
    await selectChoose("[data-test-project]", otherTask.project.name);
    await selectChoose("[data-test-task]", otherTask.name);

    // there is no validation error
    assert.dom("[data-test-review-comment] + .invalid-feedback").doesNotExist();

    // select another customer
    await selectChoose(
      "[data-test-customer]",
      taskOtherCustomer.project.customer.name,
    );

    // there now is a validation error
    assert
      .dom("[data-test-review-comment-label] + .invalid-feedback")
      .hasText(
        "Review Comment is required when moving report(s) to a different customer.",
      );

    // select a project on the other customer
    await selectChoose("[data-test-project]", taskOtherCustomer.project.name);

    // the validation error is still here
    assert
      .dom("[data-test-review-comment-label] + .invalid-feedback")
      .hasText(
        "Review Comment is required when moving report(s) to a different customer.",
      );

    // select a task on the other customer
    await selectChoose("[data-test-task]", taskOtherCustomer.name);

    // the validation error is still here
    assert
      .dom("[data-test-review-comment-label] + .invalid-feedback")
      .hasText(
        "Review Comment is required when moving report(s) to a different customer.",
      );

    await fillIn("[data-test-review-comment]", "foo bar baz.");

    // no more error
    assert
      .dom("[data-test-review-comment-label] + .invalid-feedback")
      .doesNotExist();
  });

  test("can not select needs review and verified", async function (assert) {
    this.reportIntersection.update({ review: false, billed: false });
    await visit("/analysis/edit?id=1,2,3");

    // change 'needs review' to true
    await click("[data-test-review] input");
    // check if 'verified' checkbox is disabled
    assert.dom("[data-test-verified] input").isDisabled();

    // change 'needs review' to false
    await click("[data-test-review] input");
    // change 'verified' to true
    await click("[data-test-verified] input");
    // check if 'needs review' checkbox is disabled
    assert.dom("[data-test-review] input").isDisabled();
  });

  test("can not select verified on needs review report", async function (assert) {
    this.reportIntersection.update({ billed: false });
    await visit("/analysis/edit?id=1,2,3");

    // check if 'verified' checkbox is disabled
    assert.dom("[data-test-verified] input").isDisabled();
    // change 'needs review' to false
    await click("[data-test-review] input");
    // check if 'verified' isn't disabled anymore
    assert.dom("[data-test-verified] input").isNotDisabled();
  });

  test("can not select needs review on verified report", async function (assert) {
    this.reportIntersection.update({
      review: false,
      verified: true,
      billed: false,
    });
    await visit("/analysis/edit?id=1,2,3");

    // check if 'needs review' checkbox is disabled
    assert.dom("[data-test-review] input").isDisabled();
    // change 'verified' to false
    await click("[data-test-verified] input");
    // check if 'needs review' checkbox isn't disabled anymore
    assert.dom("[data-test-review] input").isNotDisabled();
  });

  test("can not save when verified and needs review are selected on report", async function (assert) {
    this.reportIntersection.update({ billed: false });
    await visit("/analysis/edit?id=1,2,3");

    // check if 'verified' checkbox is disabled
    assert.dom("[data-test-verified] input").isDisabled();
    // remove the disabled tag and change 'verified' to true
    find("[data-test-verified] input").removeAttribute("disabled");
    await click("[data-test-verified] input");
    // click save button to trigger validations
    await click(".btn-primary");
    // validation error gets shown for 'needs review' and 'verified'
    assert
      .dom("[data-test-verified] + .invalid-feedback")
      .hasText("Report can't be set as needs review and verified.");
    assert
      .dom("[data-test-review] + .invalid-feedback")
      .hasText("Report can't be set as needs review and verified.");

    // change 'verified' to false
    await click("[data-test-verified] input");

    // validation error for 'verified' doesn't get shown anymore
    assert.dom("[data-test-verified] + .invalid-feedback").doesNotExist();
    // validation error for 'review' does still get shown
    assert
      .dom("[data-test-review] + .invalid-feedback")
      .hasText("Report can't be set as needs review and verified.");

    // change 'review' to false
    await click("[data-test-review] input");
    // validation error for 'review' doesn't get shown anymore
    assert.dom("[data-test-review] + .invalid-feedback").doesNotExist();
  });
});
