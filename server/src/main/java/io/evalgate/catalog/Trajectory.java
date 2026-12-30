package io.evalgate.catalog;

import io.evalgate.common.Problem;
import java.util.*;

/** Closed capability graph. A tool can satisfy exactly one goal. */
public final class Trajectory {
    public static final String VERSION = "trajectory-v1";
    private static final List<String> RULES = List.of("selection","arguments","dependencies",
            "redundancy","recovery","effects");
    private record Goal(List<?> after, Map<?,?> args) {}
    private final Map<String,Goal> goals = new TreeMap<>();
    private final Map<Object,String> tools = new HashMap<>();
    private final Map<String,Object> effect;

    private static void check(boolean valid) {
        if (!valid) throw Problem.invalid();
    }

    private static List<?> array(Object value, int max) {
        if (!(value instanceof List<?> list) || list.size() > max) throw Problem.invalid();
        return list;
    }

    private static Map<?,?> flat(Object value) {
        var fields = Metrics.object(value);
        fields.values().forEach(Metrics::scalar);
        return fields;
    }

    public static void validate(Map<String,Object> input, Map<String,Object> plan) {
        flat(input);
        new Trajectory(plan);
    }

    public Trajectory(Map<String,Object> plan) {
        check(plan.keySet().equals(Set.of("goals","write","values")));
        var graph = Metrics.object(plan.get("goals"));
        Metrics.name(plan.get("write"));
        check(graph.containsKey(plan.get("write")));
        effect = Map.of("write",plan.get("write"),"values",flat(plan.get("values")));
        graph.forEach((key,raw) -> {
            var goal = Metrics.object(raw);
            check(goal.keySet().equals(Set.of("tools","args","after")));
            var names = array(goal.get("tools"),4);
            check(!names.isEmpty());
            for (Object tool : names) {
                Metrics.name(tool);
                check(tools.put(tool,(String)key) == null);
            }
            var deps = array(goal.get("after"),graph.size()-1);
            deps.forEach(Metrics::name);
            check(new HashSet<>(deps).size() == deps.size());
            goals.put((String)key,new Goal(deps,flat(goal.get("args"))));
        });
        var done = new HashSet<String>();
        while (done.size() != goals.size()) {
            int before = done.size();
            goals.forEach((key,g) -> { if (done.containsAll(g.after)) done.add(key); });
            check(done.size() > before);
        }
    }

    public Map<String,Boolean> verify(Map<?,?> output, Object receipt, List<Map<String,Object>> assertions) {
        check(output.keySet().equals(Set.of("steps","writes")));
        var steps = array(output.get("steps"),32);
        var writes = array(output.get("writes"),32);
        var faults = new TreeMap<String,List<Integer>>();
        RULES.forEach(k -> faults.put(k,new ArrayList<>()));
        var missing = new TreeSet<>(goals.keySet());
        var completed = new HashSet<String>();
        var writeCalls = new ArrayList<Integer>();
        var pending = new HashMap<String,List<Integer>>();
        for (int i=1; i<=steps.size(); i++) {
            var step = Metrics.object(steps.get(i-1));
            check(step.keySet().equals(Set.of("tool","args","status")));
            Metrics.name(step.get("tool"));
            var args = flat(step.get("args"));
            boolean error = "ERROR".equals(step.get("status"));
            check(error || "OK".equals(step.get("status")));
            String key = tools.get(step.get("tool"));
            if (key == null) {
                faults.get("selection").add(i);
                if (error) faults.get("recovery").add(i);
                continue;
            }
            if (effect.get("write").equals(key)) writeCalls.add(i);
            missing.remove(key);
            var goal = goals.get(key);
            boolean correct = goal.args.equals(args);
            if (!correct) faults.get("arguments").add(i);
            if (!completed.containsAll(goal.after)) faults.get("dependencies").add(i);
            if (completed.contains(key)) faults.get("redundancy").add(i);
            if (error) pending.computeIfAbsent(key,k -> new ArrayList<>()).add(i);
            else if (correct) {
                completed.add(key);
                pending.remove(key);
            }
        }
        pending.values().forEach(faults.get("recovery")::addAll);
        Collections.sort(faults.get("recovery"));
        if (writes.isEmpty()) faults.get("effects").addAll(writeCalls);
        for (Object raw : writes) {
            var row = Metrics.object(raw);
            check(row.keySet().equals(Set.of("step","values")));
            if (!(row.get("step") instanceof Integer n) || n<1 || n>steps.size()) throw Problem.invalid();
            var values = flat(row.get("values"));
            var tool = ((Map<?,?>)steps.get(n-1)).get("tool");
            if (writes.size()!=1 || !effect.get("values").equals(values) || !effect.get("write").equals(tools.get(tool)))
                faults.get("effects").add(n);
        }
        var verified = new TreeMap<String,Boolean>();
        for (var assertion : assertions) {
            if (!(assertion.get("rule") instanceof String id)) throw Problem.invalid();
            var indices = faults.remove(id);
            check(indices != null);
            boolean business = id.equals("effects");
            var actual = new HashMap<String,Object>();
            actual.put("steps",indices);
            if (business) actual.put("count",writes.size());
            if (id.equals("selection")) actual.put("missing",List.copyOf(missing));
            boolean passed = indices.isEmpty() && !(business && writes.isEmpty())
                    && !(id.equals("selection") && !missing.isEmpty());
            String ref = business ? "writes" : "steps" + (indices.isEmpty() ? "" : "/"+(indices.getFirst()-1));
            check(assertion.equals(Map.of("rule",id,"passed",passed,"actual",actual,
                    "expected",business ? effect : Map.of("violations",0),"evidenceRef",receipt+"#/output/"+ref)));
            verified.put(id,passed);
        }
        check(faults.isEmpty());
        return verified;
    }
}
