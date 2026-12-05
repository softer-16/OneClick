import {release} from "./release.js";

const key = "oneclick-pages-demo-v1:" + new URL("./", location.href).pathname;
const alternate = "https://leetcode.com/problems/merge-sorted-array/";
export const isDemo = release.publicPreview;
export const practice = release.examples[0];
export const initialTitle = "爬楼梯";
export const alternateTitle = "合并两个有序数组";

function project({enabled, nextProblem, theme, density, recent} = {}) {
  const tasks = enabled === true ? release.examples : [];
  const device = {};
  for (const task of tasks) {
    const discussion = task.resources.find(item => item.role === "chat");
    const urls = discussion ? {[discussion.id]:"https://chatgpt.com/"} : {};
    const isPractice = task.id === practice.id;
    if (isPractice && nextProblem === true) urls[task.resources[0].id] = alternate;
    device[task.id] = {urls, first:null, mode:"primary",
      note:isPractice ? (nextProblem === true ? alternateTitle : initialTitle) : ""};
  }
  return {version:1, tasks, device, theme:["system","rose","dark"].includes(theme) ? theme : "system",
    density:density === "compact" ? density : "comfortable",
    recent:tasks.some(task => task.id === recent) ? recent : null};
}

export function readDemo() {
  try { return project(JSON.parse(localStorage.getItem(key)) ?? {}); }
  catch { return project(); }
}

export function usesAlternate(state) {
  return !!practice && state.device[practice.id]?.urls?.[practice.resources[0].id] === alternate;
}

export function demoWithExamples(state, nextProblem = false) {
  return project({...state, enabled:true, nextProblem});
}

export function writeDemo(state) {
  const settings = {enabled:state.tasks.length > 0, nextProblem:usesAlternate(state),
    theme:state.theme, density:state.density, recent:state.recent};
  const safe = project(settings);
  localStorage.setItem(key, JSON.stringify(settings));
  return safe;
}
