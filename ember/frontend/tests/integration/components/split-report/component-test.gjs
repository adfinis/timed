import { click, fillIn, render } from "@ember/test-helpers";
import { selectChoose } from "ember-power-select/test-support";
import { setupRenderingTest } from "ember-qunit";
import { authenticateSession } from "ember-simple-auth/test-support";
import { module, test } from "qunit";
import sinon from "sinon";

import SplitReport from "timed/components/split-report";
import { setupMirage } from "timed/tests/helpers/mirage";

module("Integration | Component | split report", function (hooks) {
  setupRenderingTest(hooks);
  setupMirage(hooks);

  hooks.beforeEach(async function () {
    const user = this.server.create("user", { isSuperuser: true });
    this.user = user;
    await authenticateSession({ user_id: user.id });

    // create a report with mirage and load it via the Ember Data store to get
    // an ember object and load it with the task
    const mirageReport = this.server.create("report", {
      duration: "03:00:00",
    });
    const store = this.owner.lookup("service:store");
    this.report = await store.findRecord("report", mirageReport.id, {
      include: "task,task.project,task.project.customer",
    });
  });

  test("can not split without task on second report", async function (assert) {
    const notifyService = this.owner.lookup("service:notify");
    const notifyErrorFunction = sinon.spy(notifyService, "error");

    await render(<template><SplitReport @report={{this.report}} /></template>);

    // add comment on the second report
    await fillIn("[data-test-second-report-comment]", "foobar");

    // add review comment
    await fillIn("[data-test-review-comment]", "test comment 123");

    // change duration of second report
    await fillIn("[data-test-second-report-durationpicker]", "01:00");

    // split report
    await click(".btn-primary");

    // only one notification was shown
    assert.ok(notifyErrorFunction.calledOnce);
    // the right error message was shown in the notification
    assert.strictEqual(
      notifyErrorFunction.firstCall.args[0],
      "Please select a task, enter a valid duration and write a review comment.",
    );
  });

  test("can not split without a review comment", async function (assert) {
    const notifyService = this.owner.lookup("service:notify");
    const notifyErrorFunction = sinon.spy(notifyService, "error");

    this.server.create("task");
    await render(<template><SplitReport @report={{this.report}} /></template>);

    // select customer on second report
    await selectChoose(
      "[data-test-second-report-customer]",
      ".ember-power-select-option",
      1,
    );

    // select project on second report
    await selectChoose(
      "[data-test-second-report-project]",
      ".ember-power-select-option",
      0,
    );

    // select task on second report
    await selectChoose(
      "[data-test-second-report-task]",
      ".ember-power-select-option",
      0,
    );

    // add comment on second report
    await fillIn("[data-test-second-report-comment]", "foobar");

    // change duration of second report
    await fillIn("[data-test-second-report-durationpicker]", "01:00");

    // split report
    await click(".btn-primary");

    // only one notification was shown
    assert.ok(notifyErrorFunction.calledOnce);
    // the right error message was shown in the notification
    assert.strictEqual(
      notifyErrorFunction.firstCall.args[0],
      "Please select a task, enter a valid duration and write a review comment.",
    );
  });

  test("changes the duration automatically when updating one of them", async function (assert) {
    await render(<template><SplitReport @report={{this.report}} /></template>);

    // change duration of second report
    await fillIn("[data-test-second-report-durationpicker]", "01:00");

    // duration of original report has changed automatically
    assert.dom("[data-test-original-report-durationpicker]").hasValue("02:00");
    assert.dom("[data-test-second-report-durationpicker]").hasValue("01:00");

    // change duration of second report
    await fillIn("[data-test-original-report-durationpicker]", "02:45");

    // duration of second report has changed automatically
    assert.dom("[data-test-second-report-durationpicker]").hasValue("00:15");
    assert.dom("[data-test-original-report-durationpicker]").hasValue("02:45");
  });

  test("changes invalid duration to valid duration", async function (assert) {
    await render(<template><SplitReport @report={{this.report}} /></template>);

    // change duration of second report to a way to high duration
    await fillIn("[data-test-second-report-durationpicker]", "1000:00");

    // duration of second report is the total duration of both reports minus 15 minutes
    assert.dom("[data-test-original-report-durationpicker]").hasValue("00:15");
    assert.dom("[data-test-second-report-durationpicker]").hasValue("02:45");

    // change duration of second report to a negative duration
    await fillIn("[data-test-second-report-durationpicker]", "-1000:00");

    // duration of second report is at the minimum, which is 15 minutes
    assert.dom("[data-test-original-report-durationpicker]").hasValue("02:45");
    assert.dom("[data-test-second-report-durationpicker]").hasValue("00:15");

    // change duration of original report to a way to high duration
    await fillIn("[data-test-original-report-durationpicker]", "1000:00");

    // duration of original report is at the total duration of both reports minus 15 minutes
    assert.dom("[data-test-original-report-durationpicker]").hasValue("02:45");
    assert.dom("[data-test-second-report-durationpicker]").hasValue("00:15");

    // change duration of original report to a negative duration
    await fillIn("[data-test-original-report-durationpicker]", "-1000:00");

    // duration of original report is at the minimum, which is 15 minutes
    assert.dom("[data-test-original-report-durationpicker]").hasValue("00:15");
    assert.dom("[data-test-second-report-durationpicker]").hasValue("02:45");
  });
});
