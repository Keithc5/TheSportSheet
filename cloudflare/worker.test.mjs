import test from "node:test";
import assert from "node:assert/strict";
import {check} from "./worker.mjs";
const now = Date.parse("2026-12-30T16:00:00Z");
function fake({recent=[],active="",listError=0,dispatchError=0}={}) {
  const calls=[];
  const request = async (url, options) => {
    calls.push({url,method:options.method||"GET",body:options.body});
    if (options.method==="POST") return {ok:!dispatchError,status:dispatchError||204};
    if (listError) return {ok:false,status:listError};
    const status = new URL(url).searchParams.get("status");
    return {ok:true,json:async()=>({workflow_runs:status ? (status===active?[{status}]:[]) : recent})};
  };
  return {calls,request};
}
const env={GITHUB_TOKEN:"test-only",ENABLE_DISPATCH:"true"};
test("dry run by default",async()=>{const f=fake(); assert.equal((await check({GITHUB_TOKEN:"test-only"},now,f.request)).action,"dry-run");assert.equal(f.calls.filter(c=>c.method==="POST").length,0)});
for (const active of ["queued","in_progress","pending","requested","waiting"]) test("skip "+active,async()=>{const f=fake({active});assert.equal((await check(env,now,f.request)).reason,"collector-active");assert.equal(f.calls.filter(c=>c.method==="POST").length,0)});
test("skip recent run",async()=>{const f=fake({recent:[{status:"completed",run_started_at:"2026-12-30T15:58:00Z"}]});assert.equal((await check(env,now,f.request)).reason,"recent-run")});
test("dispatch one incremental refresh when overdue",async()=>{const f=fake({recent:[{status:"completed",created_at:"2026-12-30T15:40:00Z"}]});assert.equal((await check(env,now,f.request)).action,"dispatched");const posts=f.calls.filter(c=>c.method==="POST");assert.equal(posts.length,1);assert.deepEqual(JSON.parse(posts[0].body),{ref:"main",inputs:{full:"false"}})});
test("fail closed on API error",async()=>{const f=fake({listError:403});await assert.rejects(check(env,now,f.request),/HTTP 403/);assert.equal(f.calls.filter(c=>c.method==="POST").length,0)});
test("no retry on dispatch error",async()=>{const f=fake({dispatchError:503});await assert.rejects(check(env,now,f.request),/HTTP 503/);assert.equal(f.calls.filter(c=>c.method==="POST").length,1)});
test("missing secret fails before API",async()=>{const f=fake();await assert.rejects(check({},now,f.request),/Missing GITHUB_TOKEN/);assert.equal(f.calls.length,0)});
