#!/usr/bin/env python3
from __future__ import annotations
import importlib.util,json,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; SCRIPT=ROOT/"bin/resolve-load-set.py"
SPEC=importlib.util.spec_from_file_location("resolver",SCRIPT); assert SPEC and SPEC.loader
M=importlib.util.module_from_spec(SPEC);sys.modules[SPEC.name]=M;SPEC.loader.exec_module(M)
CHILD_TIMEOUT=60
# Every child process gets a finite timeout, so a resolver that never returns fails this test instead of stalling it.
def run_bounded(argv,timeout=CHILD_TIMEOUT):return subprocess.run(argv,text=True,capture_output=True,timeout=timeout)
def inv():
 def i(s,k="skill"):return {"slug":s,"kind":k,"characters":100,"estimated_tokens":25}
 slugs=["branch","commit","create-pr","merge","code-review","skillbuilder","ticket-guard","create-ticket","update-ticket","close-ticket","ci-billing-failure-merge","coding","python","testing-frameworks","test-coverage-audit","sql","spatial","spark","databricks","unity-catalog","pipeline-jobs","analysis","scala-on-spark","postgis","geopandas","sedona","duckdb-spatial","django","django-rest-framework","react","typescript","vue","rust","stalled-session-recovery","autonomy","session-coordination","runtime-context","ask-questions","develop-guard","production-acceptance","siege-utilities--hostile-review","siege-utilities--notebook-impact","siege-utilities--error-path-tests"]
 return {"items":[i(s,"project-skill" if s.startswith("siege-utilities--") else "rule" if s in {"autonomy","session-coordination"} else "skill") for s in slugs]+[i("siege-utilities--rules","project-rule"),i("shelves--security","shelf-item")]}
def main():
 manifest=json.loads((ROOT/"catalog/resolver-manifest.json").read_text()); inventory=inv()
 a=M.select(manifest,inventory,"review this Python pull request", "github.com/siege-analytics/siege_utilities")
 slugs=[x["slug"] for x in a["selected"]]
 assert a["state"]=="matched" and slugs[0]=="siege-utilities--rules"
 assert "siege-utilities--hostile-review" in slugs and "coding" in slugs
 assert a==M.select(manifest,inventory,"review this Python pull request", "github.com/siege-analytics/siege_utilities")
 for prompt in ("Fix the FEC canonical reconstruction job for #3753 using a held-out filing.",
                "Run the canonical reconstruction job on a held-out filing.",
                "For #3753, fix the canonical reconstruction job.", "We need to fix the canonical reconstruction job",
                "The canonical reconstruction job is broken. Fix the canonical reconstruction job.",
                "Fix the failing FEC canonical reconstruction job", "Review and fix the canonical-reconstruction pipeline",
                "Can you please review our canonical reconstruction job?", "debug canonical_reconstruction jobs",
                "Fix the canonical reconstruction job so it never double counts",
                "Fix the canonical reconstruction airflow job",
                "Show the last run. Fix the canonical reconstruction job.",
                "Never double count: fix the canonical reconstruction job",
                "Schedule the canonical reconstruction job", "Analyze the canonical reconstruction job",
                "Do not touch the schema. Fix the canonical reconstruction job.",
                "#3753: fix the canonical reconstruction job", "- Fix the canonical reconstruction job",
                "Let\u2019s fix the canonical reconstruction job",
                *(f"{verb} the canonical reconstruction job" for verb in
                  ("Repair", "Rerun", "Rewrite", "Update", "Patch", "Test"))):
  job=M.select(manifest,inventory,prompt,"electinfo/airflow")
  assert [item["slug"] for item in job["selected"]]==["pipeline-jobs"],(prompt,job)
 for prompt in ("Fix the FEC parser so unparsed lines are recorded", "Fix the pipeline writer so a retry does not duplicate rows",
                "Debug the silver writer", "Repair the silver writer", "Implement the publication step for the gold tables",
                "Fix the data pipeline so reruns are safe", "Fix the partition publication step"):
  job=M.select(manifest,inventory,prompt,"electinfo/airflow")
  assert [item["slug"] for item in job["selected"]]==["pipeline-jobs"],(prompt,job)
 for prompt in ("What is the status of the data pipeline?", "Is the silver writer running?", "Fix the argument parser in the CLI",
                "Fix the markdown parser", "Fix the CI pipeline", "Review the README wording",
                "Fix the publication step for the newsroom newsletter", "Fix the publication step for the Python package release"):
  job=M.select(manifest,inventory,prompt,"electinfo/airflow")
  assert "pipeline-jobs" not in [item["slug"] for item in job["selected"]],(prompt,job)
 known,_=M.inventory_maps(inventory)
 M.validate_manifest({"routes":[{"id":"pattern-only","priority":1,"skills":["python"],"match_patterns":["x"]}]},known)
 try: M.validate_manifest({"routes":[{"id":"no-signal","priority":1,"skills":["python"],"verbs":["fix"]}]},known)
 except ValueError as exc: assert "route has no signals: no-signal" in str(exc),exc
 else: raise AssertionError("a route with no signals was accepted")
 job=M.select(manifest,inventory,"Fix the canonical reconstruction job, but do not deploy it","electinfo/airflow")
 assert {item["slug"] for item in job["selected"]}=={"develop-guard","pipeline-jobs"},job
 for prompt in ("Did the canonical reconstruction job run last night?", "Show the last run of the canonical reconstruction job.",
                "When did the canonical reconstruction job run?", "What is the status of the job?",
                "Write the canonical reconstruction job status report", "Review the canonical reconstruction job run history",
                "Fix the canonical reconstruction job README typo", "Fix the printer job",
                "The team said they fix the canonical reconstruction job on Mondays",
                "Do not fix the canonical reconstruction job", "Update the canonical reconstruction job docs",
                "Please do not, under any circumstances, run the canonical reconstruction job",
                "Did you, or anyone else, fix the canonical reconstruction job?",
                "Summarize the ticket: fix the canonical reconstruction job",
                "Write the canonical reconstruction airflow job status report",
                "Please do not fix the canonical reconstruction airflow job",
                "We can't, for now, run the canonical reconstruction job",
                "You shouldn\u2019t, for now, run the canonical reconstruction job",
                "Cannot, for now, run the canonical reconstruction job",
                "Create canonical reconstruction job tickets", "Create canonical reconstruction job issues",
                "Update the canonical reconstruction job dashboards",
                "Update the airflow dag", "Test the etl job"):
  job=M.select(manifest,inventory,prompt,"electinfo/airflow")
  assert "pipeline-jobs" not in [item["slug"] for item in job["selected"]],(prompt,job)
 coordination=M.select(manifest,inventory,"Consolidate duplicate Workspace Config sessions, respawn the steward and transfer its workers to the successor")
 assert coordination["state"]=="matched" and [x["slug"] for x in coordination["selected"]]==["session-coordination"]
 for prompt in ("Respawn the foreman and transfer its pending spokes to its successor.", "Respawn the FTH.", "Respawn the hub.",
                "Return the completed result to the foreman and continue its next eligible task.",
                "Send finished work back to your manager.", "Bring the finished work to the boss.",
                "Please send the finished work back to your direct manager.",
                "Return the completed result to the Research hub."):
  coordination=M.select(manifest,inventory,prompt)
  assert coordination["state"]=="matched" and [x["slug"] for x in coordination["selected"]]==["session-coordination"],(prompt,coordination)
 for prompt in ("Read the foreman dashboard.", "Inspect FTH activity.", "Respawn the foremanship process.", "Respawn the FTHelper process."):
  unrelated=M.select(manifest,inventory,prompt)
  assert not any(x["slug"]=="session-coordination" for x in unrelated["selected"]),(prompt,unrelated)
 for hub in ("Pipeline", "Docs"):
  handoff=M.select(manifest,inventory,f"Review this PR at this commit and return your verdict to the {hub} hub.")
  assert {x["slug"] for x in handoff["selected"]}=={"code-review","session-coordination"},handoff
 mixed=M.select(manifest,inventory,"Do not send the result to the event hub; return your verdict to the foreman.")
 assert [x["slug"] for x in mixed["selected"]]==["session-coordination"],mixed
 # Foreman also names a Ruby process manager. Screen only the ambiguous alias.
 for prompt in ("Respawn the Foreman process in the Ruby application.", "Respawn the foreman-service.",
                "Return the completed result to the Foreman process.",
                "Send the query result to the database manager.",
                "Return the completed work to the package manager.", "Return the result to the USB hub.",
                "Send the result to the event hub.", "Send the finished work to Docker Hub.",
                "Return the completed result to the Docker Hub.", "Do not send the result to your manager."):
  result=M.select(manifest,inventory,prompt)
  assert "session-coordination" not in [x["slug"] for x in result["selected"]],(prompt,result)
 mixed=M.select(manifest,inventory,"Respawn the foreman process and transfer child sessions to their owner.")
 assert "session-coordination" in [x["slug"] for x in mixed["selected"]],mixed
 for prompt in ("Update?", "Status?", "Continue.", "Resume.", "Where are you in the plan?", "Keep going.", "Resume the work.", "You stopped again.", "Why did you stop?", "Do not stop until deployment is verified.", "What is your next authorized action?"):
  continuity=M.select(manifest,inventory,prompt)
  assert continuity["state"]=="matched" and [x["slug"] for x in continuity["selected"]]==["autonomy"],(prompt,continuity)
 for prompt in ("Update the docs with the status policy.", "The status code is 500.", "Add a status column to the table.", "Update settings.yaml", "Update the settings.yaml file.", "Update Button.vue", "Update the README.md."):
  unrelated=M.select(manifest,inventory,prompt)
  assert not any(x["slug"]=="autonomy" for x in unrelated["selected"]),(prompt,unrelated)
 mixed=M.select(manifest,inventory,"Status? Also update the README.md with the rule.")
 assert mixed["state"]=="matched" and [x["slug"] for x in mixed["selected"]]==["autonomy"],mixed
 for prompt in (
  "Identify the runtime and provider: is this Craft Agents or native CLI and which model is running?",
  "Identify the runtime.",
  "What runtime is this?",
  "Which runtime is active?",
  "Which runtime am I using?",
  "What is the runtime identity?",
  "Am I in Craft Agents?",
  "Is this Craft Agents or native CLI?",
  "Is this native CLI or Craft Agents while fixing the geocoder?",
  "Which host am I using?",
  "What host is this?",
  "What model am I using?",
  "Which model am I using?",
  "What model am I using for this task?",
  "What model am I using for the task I am doing?",
  "Which model am I using for this session?",
  "What model is this?",
  "Which model is active?",
  "What AI is this?",
  "What AI is this? I am working on customer churn.",
  "Which AI am I using?",
  "Am I in Craft Agents while working on churn prediction?",
  "Which model is running in this session while I work on customer churn?",
 ):
  runtime=M.select(manifest,inventory,prompt)
  assert runtime["state"]=="matched" and [x["slug"] for x in runtime["selected"]]==["runtime-context"],(prompt,runtime)
 for prompt in (
  "Plan a model handoff for the customer churn model.",
  "Review the customer churn model handoff strategy.",
  "Which model am I using for churn prediction?",
  "What model is this customer churn pipeline using?",
  "What model is this fraud predictor using?",
  "What model is this churn predictor using?",
  "Which model is active for the geocoder?",
  "Which model am I using for fraud prediction?",
  "Which model am I using to predict churn?",
 ):
  unrelated=M.select(manifest,inventory,prompt)
  assert unrelated["state"]=="unknown" and unrelated["selected"]==[],(prompt,unrelated)
 for prompt in (
  "Plan an AI model handoff.",
  "Switch AI providers for this task.",
 ):
  handoff=M.select(manifest,inventory,prompt)
  assert handoff["state"]=="matched" and [x["slug"] for x in handoff["selected"]]==["runtime-context"],(prompt,handoff)
 generic=M.select(manifest,inventory,"write a friendly greeting","other/repo")
 assert generic["state"]=="unknown" and generic["selected"]==[] and generic["project"] is None
 for prompt in (
  "Deploy the dashboard to production and verify it works.",
  "Please deploy it.",
  "Deploy and verify the release.",
  "Finish the deployment.",
  "Close the production delivery ticket.",
  "Verify the feature works in production.",
  "Get the service running on the live site.",
  "Make the dashboard work in production.",
  "Deploy it to staging and then deploy it to production.",
  "Deploy the service to staging, then to production.",
  "Deploy the application into production.",
  "Verify the staging deployment and then deploy it to production.",
  "Verify the staging deployment and then deploy it into production.",
  "Check the deployment plan and then deploy it to production.",
  "Review the deployment script and deploy it to production.",
  "Review the deployment script and deploy it.",
  "Review and deploy the feature to production.",
  "Review the command to deploy it to production, then deploy it to production.",
  "Review the command to deploy it to production and then deploy it.",
  "Check the deployment command and verify the feature works in production.",
  "Close this ticket after verifying it is working in production.",
  "Run the production acceptance check.",
  "Write the implementation; then promote the change to production.",
  "[skill:production-acceptance]",
 ):
  result=M.select(manifest,inventory,prompt,"other/repo")
  assert result["state"]=="matched" and "production-acceptance" in [x["slug"] for x in result["selected"]],(prompt,result)
 for prompt in (
  "Implement a fix; deployment is out of scope.",
  "Deploy the feature as an implementation-only demonstration.",
  "Write documentation about production deployment.",
  "Review this production SQL query.",
  "Do not deploy to production.",
  "Design a deployment plan for production.",
  "Check the deployment plan.",
  "Deploy the application to staging.",
  "Deploy the application into staging.",
  "Review the command to deploy it to production.",
  "Please review the command to deploy it to production.",
  "Can you review the command to deploy it to production?",
  "Review the command to deploy it to production and verify the flags.",
  "Review and verify the production deployment command.",
  "Check the command to deploy it to production.",
  "Verify the command to deploy it to production.",
  "Review the deployment script and deploy it into staging.",
  "Review the deployment script and do not deploy it.",
  "Verify the local deployment.",
  "Verify the staging deployment.",
  "Verify the non-production deployment.",
  "Verify deployment in QA.",
  "Deploy the feature to the preview environment.",
  "Check the rollout in our test environment.",
  "Review and verify the production acceptance plan.",
  "Verify the rollout in a local test environment.",
  "Close ticket #123.",
  "What does production deployment mean?",
  "Review the production deployment options.",
 ):
  result=M.select(manifest,inventory,prompt,"other/repo")
  assert "production-acceptance" not in [x["slug"] for x in result["selected"]],(prompt,result)
 # The operator question protocol (#1056) loads on question-session requests. The main route's verbs split the
 # prompt into ";" clauses, so a prohibition or a "not all at once" in one clause does not erase a request in
 # another. A second, whole-prompt route catches explicit one-at-a-time requests that the verb guard skips
 # ("read-only", "update docs") and is suppressed by any negation in the prompt. Cases cover scoped corrections,
 # explicit prohibitions and stop requests, finish-without-asking requests, quoted data and token boundaries.
 def asks(prompt):
  result=M.select(manifest,inventory,prompt,"other/repo")
  return result["state"]=="matched" and "ask-questions" in [x["slug"] for x in result["selected"]]
 for prompt in (
  "use the ask questions skill","Ask me questions before you dispatch","ask me decision questions one at a time","go one question at a time",
  "Ask me questions one at a time and never go silent.","Go one question at a time and never go quiet.",
  "Ask me your questions before you update docs.",
  "In this read-only review, ask me questions one at a time.",
  "ask all your questions first","You keep acting without asking. Ask me questions one at a time.",
  "Don't ask them all at once; ask me questions one at a time.","ask your questions",
  "Don't ask questions all at once; ask me questions one at a time.","Do not ask me questions all at once; go one question at a time.",
  "I have no questions for you; please ask me questions one at a time.","No questions about naming. Ask me questions about authorization.",
  "Do not ask questions about logging; ask me questions about deployment.",
  "Ask me your questions.","Ask the operator questions before dispatching.","Please ask a question at a time.","Ask me any questions you need answered.",
 ):
  assert asks(prompt),prompt
 for prompt in (
  "write a friendly greeting","ask me before you push","review this diff","summarize the survey questions",
  "don't ask questions, just do it","do not ask questions, just do it","don't ask me questions, just do it","do not ask me questions, just do it",
  "I have no questions","ask questionstext","ask me questionset","decision questionset","one question at a timestamp",
  "Never ask questions; just do it.","Never ask me questions; just finish the job.","Don\u2019t ask questions; just do it.",
  "Do not ask your questions; just do it.","Never go one question at a time; answer my request without a survey.",
  "Proofread this sentence: 'I ask questions for a living'.","Translate 'ask me questions' into French; do not ask me anything.",
  "Review this SQL: SELECT 'ask me questions' AS prompt; do not question me.",
  "I have decision questions for you","Please don't stop to ask questions, just finish.",
  "Just finish it and don't ask me any questions.","No need to ask me any questions; just ship it.",
  "Finish the migration and only ask questions if you hit an authorization boundary.",
  "Stop asking me questions and finish the task.","Don't ask, just do it.","Stop asking questions; just do it.",
  "Don't ask me your questions, just finish.","Do not ask me questions one at a time; just ship it.",
 ):
  assert not asks(prompt),prompt
 # The skill's text carries the behaviors a load cannot show: list plus first question in one message,
 # immediate stop and revocation, defaults bounded by existing authority, and one question per turn.
 skill_text=(ROOT/"skills/ask-questions/SKILL.md").read_text()
 for required in (
  "Show the numbered list and the first fully formed question in the same message",
  "never end a turn after only listing the questions",
  "end the survey at once and do not continue the protocol",
  "apply it to that action immediately, even before the remaining answers arrive",
  "it never creates authority and never stands in for a confirmation that a protected-action policy requires",
  "Ask exactly one question per turn",
 ):
  assert required in skill_text,required
 # Known miss, tracked in #1225: clauses split only on ";", "?" and newlines, so a "Don't ..." sentence and a
 # request joined by "." form one clause that the verb guard skips. Quoted-payload exclusion is likewise
 # heuristic until #1225. This pins today's behaviour; when #1225 lands, move the prompt to the positive cases.
 assert not asks("Don't ask questions as a group. Ask your questions one at a time."),"#1225 landed: move this prompt to the positive cases"
 for token in ("[skill:ask-questions]","/ask-questions"):
  explicit_ask=M.select(manifest,inventory,token,"other/repo")
  assert [x["slug"] for x in explicit_ask["selected"]]==["ask-questions"],(token,explicit_ask)
 outside=M.select(manifest,inventory,"review this diff","other/repo")
 assert not any(x["slug"].startswith("siege-utilities--") for x in outside["selected"])
 explicit=M.select(manifest,inventory,"create ticket [skill:python]","other/repo")
 explicit_slugs=[x["slug"] for x in explicit["selected"]]
 assert "python" in explicit_slugs and "ticket-guard" in explicit_slugs and "create-ticket" in explicit_slugs
 # Every ticket action loads only its guard + corresponding action, including aliases.
 for action,terms in {
  "create-ticket":["create ticket","create issues","file an issue","open a ticket","[skill:create-ticket]","/create-ticket"],
  "update-ticket":["update ticket","update issues","edit issue","[skill:update-ticket]","/update-ticket"],
  "close-ticket":["close ticket","close issues","mark issue closed","[skill:close-ticket]","/close-ticket"],
 }.items():
  for term in terms:
   result=M.select(manifest,inventory,term,"other/repo")
   got={x["slug"] for x in result["selected"]}
   assert result["state"]=="matched" and got=={"ticket-guard",action},(term,result)
 assert any(x["route"]=="ticketing" for x in M.select(manifest,inventory,"create issue","other/repo")["selected"])
 for prompt in ("list open issues","are there any open issues","what is the new issue about"):
  result=M.select(manifest,inventory,prompt,"other/repo")
  assert result["state"]=="unknown" and result["selected"]==[],(prompt,result)
 coding_only=M.select(manifest,inventory,"resolve issue handling in this python module","other/repo")
 assert {x["slug"] for x in coding_only["selected"]}=={"coding","python"},coding_only
 for term in ("create ticket and close issue","update issue then close ticket","create issue [skill:close-ticket]","[skill:create-ticket] /update-ticket"):
  result=M.select(manifest,inventory,term,"other/repo")
  assert result["state"]=="ambiguous" and result["selected"]==[],(term,result)
 for repo in ("other/repo","git@other-host:electinfo/enterprise.git","github.com/electinfo/enterprise"):
  result=M.select(manifest,inventory,"[skill:ci-billing-failure-merge]",repo)
  assert result["state"]=="matched" and "diagnostic-only (no merge authorization)" in result["diagnostic"]
  assert {x["slug"] for x in result["selected"]}=={"ci-billing-failure-merge"}
 project_explicit=M.select(manifest,inventory,"[skill:siege-utilities--hostile-review]","github.com/siege-analytics/siege_utilities")
 assert "siege-utilities--hostile-review" in [x["slug"] for x in project_explicit["selected"]]
 foreign_project_explicit=M.select(manifest,inventory,"[skill:siege-utilities--hostile-review] /siege-utilities--rules","git@other-host:siege-analytics/siege_utilities.git")
 assert not any(x["slug"].startswith("siege-utilities--") for x in foreign_project_explicit["selected"])
 assert "siege-utilities--hostile-review" in foreign_project_explicit["diagnostic"] and "siege-utilities--rules" in foreign_project_explicit["diagnostic"]
 path_prompt=M.select(manifest,inventory,"inspect /tmp/python then create ticket","other/repo")
 path_slugs=[x["slug"] for x in path_prompt["selected"]]
 assert "ticket-guard" in path_slugs
 assert not any(x["route"]=="explicit" for x in path_prompt["selected"])
 shelf=M.select(manifest,inventory,"Use [skill:shelves--security]","other/repo")
 assert shelf["state"]=="unknown" and shelf["selected"]==[] and "rejected explicit" in shelf["diagnostic"]
 unknown_explicit=M.select(manifest,inventory,"create ticket [skill:not-real]","other/repo")
 assert "ticket-guard" in [x["slug"] for x in unknown_explicit["selected"]]
 assert "not-real" in unknown_explicit["diagnostic"]
 many_slugs=[x["slug"] for x in inventory["items"] if x["kind"]=="skill" and x["slug"] not in {"update-ticket","close-ticket"}][:13]
 over_count=M.select(manifest,inventory," ".join(f"[skill:{slug}]" for slug in many_slugs),"other/repo")
 assert over_count["state"]=="over-budget" and over_count["selected"]==[] and over_count["selected_content"]["items"]>12
 huge=json.loads(json.dumps(inventory))
 next(x for x in huge["items"] if x["slug"]=="python")["characters"]=90000
 next(x for x in huge["items"] if x["slug"]=="python")["estimated_tokens"]=22500
 over_content=M.select(manifest,huge,"[skill:python]","other/repo")
 assert over_content["state"]=="over-budget" and over_content["selected"]==[] and "kernel only" in over_content["diagnostic"]
 bad=json.loads(json.dumps(manifest));bad["routes"][0]["skills"]=["missing"]
 try:M.select(bad,inventory,"create branch","other/repo")
 except ValueError as e:assert "unknown slug" in str(e)
 else:raise AssertionError("unknown manifest slug passed")
 bad=json.loads(json.dumps(manifest));bad["routes"][0]["skills"]=["shelves--security"]
 try:M.select(bad,inventory,"create branch","other/repo")
 except ValueError as e:assert "shelf cannot auto-select" in str(e)
 else:raise AssertionError("shelf route passed")
 bad=json.loads(json.dumps(manifest));bad["routes"][0]["exclude_patterns"]=["["]
 try:M.select(bad,inventory,"identify runtime","other/repo")
 except ValueError as e:assert "invalid exclude pattern" in str(e)
 else:raise AssertionError("invalid exclusion regex passed")
 bad=json.loads(json.dumps(manifest));bad["projects"][0]["always"]=["shelves--security"]
 try:M.select(bad,inventory,"review this diff","github.com/siege-analytics/siege_utilities")
 except ValueError as e:assert "shelf cannot auto-select" in str(e)
 else:raise AssertionError("project always shelf passed")
 ambiguous=json.loads(json.dumps(manifest));ambiguous["routes"]=[
  {"id":"a","priority":1,"terms":["build"],"skills":["coding"],"exclusive_group":"mode"},
  {"id":"b","priority":1,"terms":["build"],"skills":["python"],"exclusive_group":"mode"}]
 ambiguous["projects"]=[]
 result=M.select(ambiguous,inventory,"build this","other/repo")
 assert result["state"]=="ambiguous" and result["selected"]==[]
 assert M.select(manifest,inventory,"[skill:shelves--security]", "other/repo")["selected"]==[]
 assert M.norm_repo("git@github.com:Siege-Analytics/siege_utilities.git")=="github.com/siege-analytics/siege_utilities"
 assert M.norm_repo("https://github.com/siege-analytics/siege_utilities.git")=="github.com/siege-analytics/siege_utilities"
 assert M.norm_repo("ssh://git@github.com/siege-analytics/siege_utilities.git")=="github.com/siege-analytics/siege_utilities"
 spoofed=M.select(manifest,inventory,"review this diff","git@other-host:siege-analytics/siege_utilities.git")
 assert spoofed["project"] is None and not any(x["slug"].startswith("siege-utilities--") for x in spoofed["selected"])
 with tempfile.TemporaryDirectory() as raw:
  malformed=Path(raw)/"manifest.json";malformed.write_text('{"routes":null}')
  proc=run_bounded([sys.executable,str(SCRIPT),"--manifest",str(malformed)])
  assert proc.returncode==1 and json.loads(proc.stdout)["state"]=="error" and not proc.stderr
 # The bound is real: a child that never returns is killed at the timeout rather than stalling the suite.
 started=time.monotonic();timed_out=False
 try:run_bounded([sys.executable,"-c","import time;time.sleep(10)"],timeout=1)
 except subprocess.TimeoutExpired as exc:timed_out=exc.timeout==1
 assert timed_out,"non-returning child was not bounded"
 assert time.monotonic()-started<5,"bounded child took too long to stop"
 print("resolve_load_set_test: PASS")
if __name__=="__main__":main()
