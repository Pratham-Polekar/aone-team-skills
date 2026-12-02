# Verified Model API recipes (Service Studio MCP, contract 2)

Everything here ran successfully on 2 Dec 2026 against aOne_Mobile_Lib / aOneMobile. Load the `servicestudio-mcp-oml` skill too: it holds the general contract (full `eSpace => { … }` lambda, no `Save`, `imports: []`, sandbox rules). Every write is the same loop:

```
startOmlEditSession → applyModelApiCode (… throw new Exception("PROBE:" + report)) → read report + validationMessages
→ same code without the throw → omlMerge(mutatedOmlPath) → endOmlEditSession → getValidationMessages(error) → user publishes
```

`omlMerge` can sit for minutes while Service Studio shows Compare & Merge. If it times out, ask the user to accept the window. Don't merge again blindly.

## Contents
1. Traps (read first)
2. API helper template (aOne_Mobile_Lib)
3. Register a helper in a dispatcher (+ overflow dispatcher)
4. Client wrapper template (aOneMobile)
5. Clone a screen onto the API
6. Layout pass (mandatory before merge)

## 1. Traps

| Symptom | Cause / fix |
|---|---|
| Probe compile error `'IObject' does not contain 'Name'` | `IRefreshDataNode.DataSource` is a bare `IObject`. Compare it by reference to the aggregate object (`rn.DataSource == aggHist`). |
| `IUserException` has no `Description` | Don't set it. |
| REST `IsSensitive` enum | Values are `Sensitive` / `NotSensitive`, not Yes/No. |
| Token failure returns 500 instead of 401 | In OnAuthentication, call HTTPRequestHandler `SetStatusCode(401)` before raising the user exception. |
| Empty list / false missing from JSON | Set `serializeNode.SerializeDefaultValues = true`, and `DefaultValueBehavior.Send` on exposed REST. |
| `It is only possible to set the Label when the SwitchCondition's Target is not null` | Set `cond.Target` first, then `cond.Label`. |
| Data action error "must set a value to Out1" | `CreateDataAction` adds a default `Out1`; delete it: `da.OutputParameters.ToList().ForEach(p => p.Delete())`. |
| Dropdown Options Text/Value can't see `FetchX` or the structure name | For a list of structures, the option expressions see only the item's fields: use just `LeaveTypeName`. |
| `getScreen` shows sorts without direction | Read `getSerializedObjectByNameAndType` (type `OutSystems.Model.UI.Mobile.IMobileScreen`) and grep `SortDirection`. |
| Need GetRequestHeader / SetStatusCode / User_Login / a producer action | It must already be referenced. The Model API can't add dependencies, so ask the user (Manage Dependencies). |
| A new exposed REST API needs a method | Create it in the same lambda; a REST API with 0 methods is a validation error. |
| Auth flow node of the exposed REST API | `api.GetAllDescendantsOfType<ServiceStudio.Plugin.RESTService.IRestServiceAuthenticationFlow>().Single()`. Setting `Authentication = Custom` creates it with default nodes; delete them and rebuild. |
| New REST methods come with Start/End nodes | `m.Nodes.ToList().ForEach(x => x.Delete())` before building. |
| Consumed REST callback | `api.CreateOnAfterResponseCallback()` already holds an Assign `CustomizedResponse = Response`; append `CustomizedResponse.StatusCode`. |
| Long `getScreen` / `runQuery` output gets saved to a file | Paths over 260 characters break Python; `cp` the file into the scratchpad first, then parse it. |
| "Action Flow auto arrange completed" after apply | The host may move nodes. Re-check overlaps on the live module after the merge, with a probe that only measures. |
| `omlPublish` → `blocked` | No publish permission. Ask the user to publish; don't retry. |

## 2. API helper template (aOne_Mobile_Lib)

```csharp
eSpace => {
    var sys = eSpace.References.Named("(System)");
    var userE = sys.Entities.OfType<OutSystems.Model.Data.IServerEntitySignature>().Named("User");
    var setSc = eSpace.References.Named("HTTPRequestHandler").ServerActions.Named("SetStatusCode");
    var ber = eSpace.ServerActions.Named("BuildErrorResponse");
    var bsr = eSpace.ServerActions.Named("BuildSuccessResponse");
    var ctx = eSpace.ServerActions.Named("SetApiUserContext");
    var respS = eSpace.Structures.Named("APIResponse");

    // 1. structures: <Kind>_<Screen>_<Action>_Input / _Output (+ _Record); Input always has UserId
    var inS = eSpace.CreateStructure("Read_<Screen>_<Action>_Input");
    var u = inS.CreateAttribute("UserId"); u.DataType = userE.IdentifierType;
    // … other inputs …
    var outS = eSpace.CreateStructure("Read_<Screen>_<Action>_Output");
    // … list attributes: a.DataType = eSpace.GetOrCreateListType(recordStructure);

    // 2. helper skeleton
    var h = eSpace.CreateServerAction("Read_<Screen>_<Action>_Helper");
    var p = h.CreateInputParameter("ActionInput"); p.DataType = eSpace.TextType; p.IsMandatory = true;
    var r = h.CreateOutputParameter("Response"); r.DataType = respS;
    var st = h.CreateLocalVariable("Step"); st.DataType = eSpace.TextType;
    var ov = h.CreateLocalVariable("Output"); ov.DataType = outS;
    var s = h.CreateNode<OutSystems.Model.Logic.Nodes.IStartNode>();
    var a1 = h.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>(); s.Target = a1; a1.CreateAssignment("Step", "\"parse\"");
    var des = h.CreateNode<OutSystems.Model.Logic.Nodes.IJSONDeserializeNode>("DeserializeInput"); a1.Target = des;
    des.DataType = inS; des.SetJSONString("ActionInput");
    var a2 = h.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>(); des.Target = a2; a2.CreateAssignment("Step", "\"run\"");
    var cx = h.CreateNode<OutSystems.Model.Logic.Nodes.IExecuteServerActionNode>("SetApiUserContext"); a2.Target = cx;
    cx.Action = ctx; cx.SetArgumentValue(ctx.InputParameters.Named("UserId"), "DeserializeInput.Data.UserId");
    var ifA = h.CreateNode<OutSystems.Model.Logic.Nodes.IIfNode>(); cx.Target = ifA; ifA.SetCondition("SetApiUserContext.IsAuthorized");
    // false → SetStatusCode(401) → BuildErrorResponse("User not authorized.") → Assign Response → End
    // true  → validation Ifs (400 + message) → aggregates (replicate the screen; filters use GetUserId())
    //         → For Each + ListAppend into Output → Serialize("Output", SerializeDefaultValues = true)
    //         → BuildSuccessResponse(SerializeOutput.JSON) → Assign Response → End
    // handler: AllExceptions (AbortTransaction = true for Changes, LogError = true)
    //   → SetStatusCode(If(Step = "parse", 400, 500)) → BuildErrorResponse(If(Step = "parse", "Invalid ActionInput.", "<generic>")) → own End
}
```

Rules that held in testing:
- Copy local values into **local variables** before using them in aggregate filters (`HistFilter = DeserializeInput.Data.HistFilter`).
- Aggregates: `agg.AsDatabaseAggregate.CreateSource(entitySig)`, `CreateJoin()` (`LeftSource`/`RightSource`/`JoinType`/`SetCondition`), `CreateFilter`, `CreateSort()` + `SortDirection = OutSystems.Model.Enumerations.Sort.Descending`, `SetMaxRecords("50")`.
- Static entity references in expressions work as `Entities.LeaveStatus.Approved`.
- Business failures (not found, not allowed) → 200 with IsSuccess false; for another user's record use the **same** "not found" message, so you don't leak existence.
- For writes: re-read the record after calling the business action, and return the new state plus a user message.
- A local helper in the lambda (`OutSystems.Model.Logic.IServerAction Make(…, out IIfNode ifAuth)`) avoids repeating the skeleton. Local functions with `out` parameters compile fine.

## 3. Register a helper in a dispatcher

```csharp
var d = eSpace.ServerActions.Named("Read_Dispatcher_01");
var sw = d.Nodes.OfType<OutSystems.Model.Logic.Nodes.ISwitchNode>().Single();
if (sw.Conditions.Count() >= 10) throw new Exception("FULL: use or create Read_Dispatcher_02");
var call = d.CreateNode<OutSystems.Model.Logic.Nodes.IExecuteServerActionNode>(helper.Name);
call.Action = helper; call.SetArgumentValue(helper.InputParameters.Named("ActionInput"), "ActionInput");
var cond = sw.CreateCondition();
cond.SetValue("MethodName = \"Read-<Screen>-<Action>\"");
cond.Target = call;                 // Target BEFORE Label
cond.Label = "Read-<Screen>-<Action>";
var asg = d.CreateNode<OutSystems.Model.Logic.Nodes.IAssignNode>(); call.Target = asg;
asg.CreateAssignment("Response", helper.Name + ".Response");
var end = d.CreateNode<OutSystems.Model.Logic.Nodes.IEndNode>(); asg.Target = end;
```

Overflow, at the 11th method: create `Read_Dispatcher_02` like `_01` (inputs MethodName and ActionInput, output Response, one Switch, Otherwise → BuildErrorResponse("Unsupported MethodName.")). In `_01`, retarget the Switch's `OtherwiseTarget` to an Execute of `_02` (pass MethodName and ActionInput) → Assign Response = `Read_Dispatcher_02.Response` → End. Then delete `_01`'s old Otherwise nodes. Test the first, 10th and 11th methods and an unsupported one.

## 4. Client wrapper template (aOneMobile)

```csharp
// DTOs: eSpace.CreateStructure("MobileAPI_<Screen>_<Thing>"), x.Folder = <Structures folder "MobileAPI">
//   (eSpace.Folders.Single(f => f.Name == "MobileAPI" && …) or CreateFolder(ESpaceTreeFolder.Structures, "MobileAPI") if missing)
//   ids use entity IdentifierType (TimeOff, LeaveType, …) so existing navigation arguments keep working.
var call = eSpace.ServerActions.Single(a => a.Name == "MobileAPI_Call");   // inputs IsChanges, MethodName, ActionInput
var h = eSpace.CreateServerAction("MobileAPI_<Screen><Action>");
// inputs: only screen-chosen values (filters, record id). NEVER a UserId.
// outputs: Data (output DTO), IsSuccess, ErrorMessage; local Input (input DTO)
// Start → Assign Input.UserId = GetUserId() (+ other inputs) → JSONSerialize("SerializeInput", Data "Input", SerializeDefaultValues = true)
// → Execute MobileAPI_Call(IsChanges, "\"<MethodName>\"", SerializeInput.JSON)
// → If MobileAPI_Call.IsSuccess
//      T → JSONDeserialize("DeserializeOutput", DataType = output DTO, MobileAPI_Call.ActionOutput) → Data = DeserializeOutput.Data, IsSuccess = True → End
//      F → IsSuccess = False, ErrorMessage = MobileAPI_Call.ErrorMessage → End
// AllExceptions handler (AbortTransaction = false) → IsSuccess False, generic message → own End
```

The MyLeave wrappers (`MobileAPI_MyLeaveInit/History/Withdraw`) are working examples; read them with `getServerAction` and copy their shape.

## 5. Clone a screen onto the API

```csharp
var flow = eSpace.MobileFlows.Single(f => f.Name == "MainFlow");
var orig = flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileScreen>().Single(s => s.Name == "<Screen>");
string Snap() => string.Join("|", orig.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().Select(e => e.Text).ToArray())
                 + "#" + orig.GetAllDescendantsOfType<OutSystems.Model.IObject>().Count();
var before = Snap();
var clone = (OutSystems.Model.UI.Mobile.IMobileScreen)flow.Duplicate(orig);    // keeps widgets, roles, CSS, actions
clone.Name = "<Screen>_API";
var aggs = clone.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.IScreenAggregate>().ToList();

// data action
var da = clone.CreateDataAction("Fetch<Thing>");
da.OutputParameters.ToList().ForEach(p => p.Delete());       // drop default Out1
da.Fetch = OutSystems.Model.Enumerations.DataSourceFetch.AtStart;
var o = da.CreateOutputParameter("Records"); o.DataType = eSpace.GetOrCreateListType(recordDto);
// Start → Execute wrapper (args may read screen locals, e.g. "HistFilter") → Assign outputs from <wrapper>.Data… and ErrorMessage → End

// refresh nodes: compare by reference
foreach (var rn in clone.GetAllDescendantsOfType<OutSystems.Model.Logic.Nodes.IRefreshDataNode>().ToList()) {
    if (rn.DataSource == aggX) rn.DataSource = da;
    rn.SetMaxRecords(null);
}

// expressions: explicit mapping, most specific first
foreach (var ex in clone.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>().ToList()) {
    string t; try { t = ex.Text; } catch { continue; }
    if (t == null) continue;
    var n = t.Replace("GetX.List.Current.Entity.Id", "FetchX.Records.Current.EntityId")
             .Replace("GetX.List.Current.Entity.", "FetchX.Records.Current.")
             .Replace("GetX.List", "FetchX.Records")
             .Replace("GetX.IsDataFetched", "FetchX.IsDataFetched");
    if (n != t) ex.Text = n;   // setting Text may replace the expression object; don't reuse ex afterwards
}
// screen actions: insert Execute <wrapper> before the old If; set the If to <wrapper>.IsSuccess;
//   messages = <wrapper>.Data.Message / <wrapper>.ErrorMessage; Delete() the old server call node.
foreach (var a in aggs) a.Delete();

var left = clone.GetAllDescendantsOfType<OutSystems.Model.Expressions.IExpression>()
    .Select(e => { try { return e.Text ?? ""; } catch { return ""; } })
    .Where(t => aggs.Any(a => t.Contains(a.Name + "."))).ToList();
if (left.Count > 0 || before != Snap()) throw new Exception("ABORT leftovers=" + left.Count + " originalChanged=" + (before != Snap()));
```

Show the API error to the user where the screen already shows an empty state:
`If(FetchX.ErrorMessage <> "", FetchX.ErrorMessage, <original empty text>)`.

## 6. Layout pass (mandatory before merge)

Apply it only to the flows you created or changed: the helpers, the dispatcher you touched, the wrappers, and the clone's screen actions and data actions. Grid 2286 × 1371, origin (3200, 800). Side branches go into fresh columns; the main branch goes straight down.

```csharp
const int CW = 2286, RH = 1371, X0 = 3200, Y0 = 800;
string LayoutAll(IEnumerable<List<OutSystems.Model.Logic.Nodes.IActionNode>> flows) {
    var report = "";
    foreach (var nodes in flows) {
        var pos = new Dictionary<OutSystems.Model.Logic.Nodes.IActionNode, int[]>(); int maxCol = 0;
        List<OutSystems.Model.Logic.Nodes.IActionNode> Outs(OutSystems.Model.Logic.Nodes.IActionNode n) => n.Connectors.Select(c => c.Target).Where(t => t != null).ToList();
        int Size(OutSystems.Model.Logic.Nodes.IActionNode n, HashSet<OutSystems.Model.Logic.Nodes.IActionNode> seen) { if (n == null || pos.ContainsKey(n) || seen.Contains(n) || seen.Count > 300) return 0; seen.Add(n); int z = 1; foreach (var t in Outs(n)) z += Size(t, seen); return z; }
        void Place(OutSystems.Model.Logic.Nodes.IActionNode n, int row, int col) {
            if (n == null || pos.ContainsKey(n)) return;
            pos[n] = new[] { row, col }; if (col > maxCol) maxCol = col;
            OutSystems.Model.Logic.Nodes.IActionNode main = null; var sides = new List<OutSystems.Model.Logic.Nodes.IActionNode>(); bool same = false;
            if (n is OutSystems.Model.Logic.Nodes.IIfNode iff) { int st = Size(iff.TrueTarget, new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>()); int sf = Size(iff.FalseTarget, new HashSet<OutSystems.Model.Logic.Nodes.IActionNode>()); if (st >= sf) { main = iff.TrueTarget; sides.Add(iff.FalseTarget); } else { main = iff.FalseTarget; sides.Add(iff.TrueTarget); } same = true; }
            else if (n is OutSystems.Model.Logic.Nodes.ISwitchNode sw) { var cs = sw.Conditions.Select(c => c.Target).ToList(); if (cs.Count > 0) { main = cs[0]; sides.AddRange(cs.Skip(1)); } sides.Add(sw.OtherwiseTarget); if (main == null) { main = sw.OtherwiseTarget; sides.Clear(); } same = true; }
            else if (n is OutSystems.Model.Logic.Nodes.IForEachNode fe) { main = fe.Target; sides.Add(fe.CycleTarget); same = true; }
            else { var o = Outs(n); main = o.FirstOrDefault(); sides.AddRange(o.Skip(1)); }
            foreach (var sd in sides) if (sd != null && !pos.ContainsKey(sd)) Place(sd, same ? row : row + 1, maxCol + 1);
            if (main != null && !pos.ContainsKey(main)) Place(main, row + 1, col);
        }
        var start = nodes.OfType<OutSystems.Model.Logic.Nodes.IStartNode>().FirstOrDefault();
        if (start == null) continue;
        Place(start, 0, 0);
        foreach (var hn in nodes.OfType<OutSystems.Model.Logic.Nodes.IExceptionHandlerNode>()) Place(hn, 0, maxCol + 2);
        foreach (var kv in pos) { kv.Key.HorizontalPosition = X0 + kv.Value[1] * CW; kv.Key.VerticalPosition = Y0 + kv.Value[0] * RH; }
        int ov = 0;
        for (int i = 0; i < nodes.Count; i++) for (int j = i + 1; j < nodes.Count; j++)
            if (Math.Abs(nodes[i].HorizontalPosition - nodes[j].HorizontalPosition) < 1500 && Math.Abs(nodes[i].VerticalPosition - nodes[j].VerticalPosition) < 1000) ov++;
        int unplaced = nodes.Count(nn => !pos.ContainsKey(nn) && !(nn is OutSystems.Model.Logic.Nodes.ICommentNode));
        if (ov > 0 || unplaced > 0) report += "ov=" + ov + " unplaced=" + unplaced + "; ";
    }
    return report;
}
// usage: var rep = LayoutAll(new[] { helper.Nodes.ToList(), dispatcher.Nodes.ToList() }); if (rep != "") throw new Exception("LAYOUT:" + rep);
// screen actions: clone.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.IScreenAction>().Select(a => a.Nodes.ToList())
// data actions: da.Nodes.ToList()
```

After the merge, verify on the live module with a measuring-only probe (`startOmlEditSession` → apply a lambda that counts overlaps and throws `PROBE:` → `endOmlEditSession`).
