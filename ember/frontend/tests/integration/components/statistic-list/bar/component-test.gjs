import { find, render } from "@ember/test-helpers";
import { setupRenderingTest } from "ember-qunit";
import { module, test } from "qunit";

import Bar from "timed/components/statistic-list/bar";

module("Integration | Component | statistic list/bar", function (hooks) {
  setupRenderingTest(hooks);

  test("renders", async function (assert) {
    await render(<template><Bar @value={{0.5}} /></template>);

    const element = this.element.querySelector(".statistic-list-bar");

    assert.ok(element);

    assert.strictEqual(
      window.getComputedStyle(element).getPropertyValue("--value").trim(),
      "0.5",
    );
  });

  test("The element should have remaining class if the remaining is defined", async function (assert) {
    await render(
      <template><Bar @value={{0.5}} @remaining={{0.25}} /></template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingEelement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.ok(remainingEelement);

    assert.true(remainingEelement.classList.contains("remaining"));
    assert.true(remainingEelement.classList.contains("before:bg-success"));
    assert.strictEqual(
      window
        .getComputedStyle(remainingEelement)
        .getPropertyValue("--value")
        .trim(),
      "0.25",
    );
    assert.strictEqual(
      window.getComputedStyle(element).getPropertyValue("--value").trim(),
      "0.5",
    );
  });

  test("The element should not have remaining class if the remaining is not defined", async function (assert) {
    await render(<template><Bar @value={{0.5}} /></template>);

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingEelement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.notOk(remainingEelement);

    assert.false(element.classList.contains("remaining"));
  });

  test("The Chart color is blue when spent effort is in the budget", async function (assert) {
    await render(
      <template><Bar @value={{1}} @goal={{1}} @remaining={{0}} /></template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingElement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.notOk(remainingElement);

    assert.false(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
  });

  test("The Chart color is green when spent effort is in the budget and the task is archived", async function (assert) {
    await render(
      <template>
        <Bar @value={{1}} @archived={{true}} @goal={{1}} @remaining={{0}} />
      </template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingElement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.notOk(remainingElement);

    assert.false(element.classList.contains("before:bg-danger"));
    assert.true(element.classList.contains("before:bg-success"));
  });

  test("The Chart color is RED when spent effort is over the budget", async function (assert) {
    await render(
      <template>
        <Bar @value={{0.5}} @goal={{0.4}} @remaining={{0}} />
      </template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");

    assert.ok(element);

    assert.true(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
  });

  test("The Chart color is red when spent effort is over the budget", async function (assert) {
    await render(
      <template><Bar @value={{2}} @goal={{1}} @remaining={{0}} /></template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");

    assert.ok(element);

    assert.true(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
  });

  test("The Chart color is blue & there is remaining when spent effort is in the budget", async function (assert) {
    await render(
      <template>
        <Bar @value={{0.25}} @goal={{1}} @remaining={{0.5}} />
      </template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingElement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.ok(remainingElement);

    assert.true(remainingElement.classList.contains("before:bg-success"));
    assert.false(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
  });

  test("The Chart color is blue & the remaining is red when spent effort is in the budget, and the remaining is over the budget", async function (assert) {
    await render(
      <template><Bar @value={{0.5}} @goal={{1}} @remaining={{1}} /></template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingElement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.ok(remainingElement);

    assert.false(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
    assert.true(remainingElement.classList.contains("before:bg-success"));
  });

  test("The Chart color is red & the remaining is red when spent effort is over the budget, and the remaining is over the budget", async function (assert) {
    await render(
      <template><Bar @value={{1}} @goal={{0.5}} @remaining={{1}} /></template>,
    );

    const element = this.element.querySelector(".statistic-list-bar");
    const remainingEelement = this.element.querySelector(".remaining");

    assert.ok(element);
    assert.ok(remainingEelement);

    assert.true(remainingEelement.classList.contains("before:bg-danger"));
    assert.true(element.classList.contains("before:bg-danger"));
    assert.false(element.classList.contains("before:bg-success"));
  });

  test("renders a goal indicator at the budget position", async function (assert) {
    await render(<template><Bar @value={{0.5}} @goal={{0.75}} /></template>);

    const goal = find("[data-test-bar-goal]");

    assert.ok(goal);
    assert.strictEqual(
      window.getComputedStyle(goal).getPropertyValue("--value").trim(),
      "0.75",
    );
  });

  test("does not render a goal indicator without a budget", async function (assert) {
    await render(<template><Bar @value={{0.5}} @goal={{0}} /></template>);

    assert.dom("[data-test-bar-goal]").doesNotExist();
  });

  test("limits the goal indicator position to 99 percent", async function (assert) {
    await render(<template><Bar @value={{0.5}} @goal={{1}} /></template>);

    const goal = find("[data-test-bar-goal]");

    assert.ok(goal);
    assert.strictEqual(
      window.getComputedStyle(goal).getPropertyValue("--value").trim(),
      "0.99",
    );
  });
});
