import { click, fillIn, currentURL, visit } from "@ember/test-helpers";
import { selectChoose } from "ember-power-select/test-support";
import { authenticateSession } from "ember-simple-auth/test-support";
import { module, test } from "qunit";

import { setupApplicationTest } from "timed/tests/helpers";
import { setBreakpoint } from "timed/tests/helpers/responsive";

module("Acceptance | analysis split report", function (hooks) {
  setupApplicationTest(hooks);

  hooks.beforeEach(async function () {
    setBreakpoint("md");
    const user = this.server.create("user", { isSuperuser: true });
    this.user = user;
    await authenticateSession({ user_id: user.id });
  });

  test("can split", async function (assert) {
    // create a report with mirage and load it via the Ember Data store to get
    // an ember object and load it with the task
    const mirageReport = this.server.create("report", {
      duration: "03:00:00",
    });
    const store = this.owner.lookup("service:store");
    this.report = await store.findRecord("report", mirageReport.id, {
      include: "task,task.project,task.project.customer",
    });

    await visit("analysis");

    // set filter for customer
    await selectChoose(
      "[data-test-filter-customer]",
      ".ember-power-select-option",
      0,
    );

    // save current url with query params to compare later
    const previousURL = currentURL();
    await visit(`/analysis/split/${this.report.id}`);

    let res = {};

    this.server.post(
      `reports/${this.report.id}/split`,
      (_, { requestBody }) => {
        res = JSON.parse(requestBody);
      },
    );

    // set filter for customer
    await selectChoose(
      "[data-test-second-report-customer]",
      ".ember-power-select-option",
      1,
    );

    // set filter for project
    await selectChoose(
      "[data-test-second-report-project]",
      ".ember-power-select-option",
      0,
    );

    // set filter for task
    await selectChoose(
      "[data-test-second-report-task]",
      ".ember-power-select-option",
      0,
    );

    // change duration of second report
    await fillIn("[data-test-second-report-durationpicker]", "01:00");

    // add comment on second report
    await fillIn("[data-test-second-report-comment]", "foobar");

    // add review comment
    await fillIn("[data-test-review-comment]", "test comment 123");

    // split report
    await click(".btn-primary");

    const {
      data: { attributes },
    } = res;

    assert.deepEqual(Object.keys(attributes), [
      "updated_original_report",
      "second_report",
      "review_comment",
    ]);

    // the query params are the same as before the split
    assert.strictEqual(currentURL(), previousURL);
  });

  test("it shows split button", async function (assert) {
    await this.server.create("report", { duration: "01:00:00" });
    await visit("analysis");

    // set filter for customer
    await selectChoose(
      "[data-test-filter-customer]",
      ".ember-power-select-option",
      0,
    );
    // select a report
    await click("tbody > tr:nth-child(1)");

    // split button exists, since one report was selected with a duration of more than or equal to 30 minutes
    assert.dom("[data-test-split]").exists();
  });

  test("it doesn't show split button when selecting two reports", async function (assert) {
    await this.server.createList("report", 2, { duration: "01:00:00" });
    await visit("analysis");

    // set filter for customer
    await selectChoose(
      "[data-test-filter-customer]",
      ".ember-power-select-option",
      0,
    );

    // split button does not exist, since no report was selected
    assert.dom("[data-test-split]").doesNotExist();

    // select two reports
    await click("tbody > tr:nth-child(1)");
    await click("tbody > tr:nth-child(2)");

    // split button does not exist, since two reports were selected
    assert.dom("[data-test-split]").doesNotExist();
  });

  test("it doesn't show split button when selecting report with 15 minute duration", async function (assert) {
    await this.server.create("report", { duration: "00:15:00" });
    await visit("analysis");

    // set filter for customer
    await selectChoose(
      "[data-test-filter-customer]",
      ".ember-power-select-option",
      0,
    );

    // create report with 15 minute duration
    this.server.create("report", {
      duration: "00:15:00",
    });

    // select report
    await click("tbody > tr:nth-child(1)");

    // split button does not exist, since the duration of the report is less
    // than 30 minutes
    assert.dom("[data-test-split]").doesNotExist();
  });
});
