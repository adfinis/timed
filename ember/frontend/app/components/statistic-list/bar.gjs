import { concat } from "@ember/helper";
import Component from "@glimmer/component";
import style from "ember-style-modifier";
import { and, gt, lte } from "ember-truth-helpers";

const STATISTICS_LIST_BAR_CLASSES = [
  "absolute",
  "h-5",
  "w-full",
  "overflow-hidden",
  "before:block",
  "before:h-full",
  "before:w-full",
  "before:-translate-x-[calc((1-var(--value))*100%)]",
].join(" ");

const GOAL_BEFORE_CLASSES = [
  "before:absolute",
  "before:bottom-full",
  "before:-translate-x-1/2",
  "before:border-x-4",
  "before:border-t-4",
  "before:border-x-transparent",
];

const GOAL_AFTER_CLASSES = [
  "after:absolute",
  "after:top-full",
  "after:-translate-x-1/2",
  "after:border-x-4",
  "after:border-b-4",
  "after:border-x-transparent",
];

const GOAL_CLASSES = GOAL_BEFORE_CLASSES.concat(GOAL_AFTER_CLASSES).join(" ");

export default class StatisticListBar extends Component {
  get didFinishEffortsInBudget() {
    return (
      this.args.remaining === 0 &&
      !this.didFinishEffortsOverBudget &&
      this.args.archived
    );
  }

  get didFinishEffortsOverBudget() {
    return this.args.value > this.args.goal;
  }

  get spentEffortsBarColor() {
    if (this.didFinishEffortsInBudget) {
      return "before:bg-success";
    }
    if (this.didFinishEffortsOverBudget) {
      return "before:bg-danger";
    }
    return "before:bg-primary";
  }
  <template>
    <div class="relative">
      <div class="statistic-list-bar-wrapper relative h-5">
        <div
          ...attributes
          class="statistic-list-bar
            {{STATISTICS_LIST_BAR_CLASSES}}
            {{this.spentEffortsBarColor}}
            z-10 before:rounded-r"
          {{style --value=(concat @value)}}
        ></div>
        {{#if (and @remaining (lte @remaining 1))}}
          <div
            ...attributes
            class="statistic-list-bar remaining
              {{STATISTICS_LIST_BAR_CLASSES}}
              before:rounded-r
              {{if
                (gt @remaining @goal)
                'before:bg-danger'
                'before:bg-success'
              }}"
            {{style --value=(concat @remaining)}}
          ></div>
        {{/if}}
      </div>
      {{#if @goal}}
        <div
          ...attributes
          data-test-bar-goal
          class="statistic-list-bar-goal pointer-events-none absolute inset-y-0 left-[calc(var(--value)*100%)] z-20
            {{GOAL_CLASSES}}
            {{if
              (gt @value @goal)
              'before:border-t-foreground-primary after:border-b-foreground-primary'
              'before:border-t-danger after:border-b-danger'
            }}"
          {{style --value=(concat (Math.min "0.99" @goal))}}
        ></div>
      {{/if}}
    </div>
  </template>
}
