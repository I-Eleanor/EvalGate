package io.evalgate.catalog;

import io.evalgate.common.Problem;
import java.util.*;

/** Recompute from the immutable input, even after successful observer authentication. */
public final class Rag {
    public static final String VERSION = "rag-v1";
    private static final Set<String> REQUIRED = Set.of("left","right","source","depth");
    private static final Set<String> TEXT = Set.of("question","reference","leftAnswer","rightAnswer");

    private static void check(boolean ok) {
        if (!ok) throw Problem.invalid();
    }

    private static List<?> docs(Object raw, int limit) {
        if (!(raw instanceof List<?> list) || list.size() > limit) throw Problem.invalid();
        for (Object doc : list) {
            check(doc instanceof String s && s.matches("[A-Za-z][A-Za-z0-9_-]{0,23}"));
            Metrics.scalar(doc);
        }
        return list;
    }

    public static void validate(Map<String,Object> input, Map<String,Object> plan) {
        check(plan.keySet().equals(Set.of("k","relevant")));
        check(input.keySet().containsAll(REQUIRED));
        var extra = new HashSet<>(input.keySet());
        extra.removeAll(REQUIRED);
        check(extra.isEmpty() || extra.equals(TEXT));
        extra.add("source");
        for (String key : extra) {
            check(input.get(key) instanceof String);
            Metrics.scalar(input.get(key));
        }
        check(input.get("depth") instanceof Integer d && d <= 32
                && plan.get("k") instanceof Integer k && k >= 1 && k <= d);
        for (String side : List.of("left","right")) docs(input.get(side),(int)input.get("depth"));
        var gold = docs(plan.get("relevant"),32);
        check(new HashSet<>(gold).size() == gold.size());
    }

    private static boolean supported(Object raw, Object reference) {
        if (!(raw instanceof Map<?,?> judge)) throw Problem.invalid();
        check(judge.keySet().equals(Set.of("rubric","quote","score","reason"))
                && "support-v1".equals(judge.get("rubric")) && reference.equals(judge.get("quote")));
        Object score = judge.get("score");
        if ("A".equals(score)) {
            check("insufficient".equals(judge.get("reason")));
            return false;
        }
        check(score instanceof Integer i && i >= 0 && i <= 2
                && List.of("unsupported","partial","complete").get(i).equals(judge.get("reason")));
        return Integer.valueOf(2).equals(score);
    }

    public static Map<String,Boolean> verify(Map<String,Object> input, Map<String,Object> plan,
            Object side, Map<?,?> output, Object receipt, List<Map<String,Object>> assertions) {
        validate(input,plan);
        boolean semantic = input.containsKey("reference");
        check("left".equals(side) || "right".equals(side));
        check(output.keySet().equals(semantic ? Set.of("ranking","judge") : Set.of("ranking")));
        var ranking = (List<?>)input.get(side);
        check(ranking.equals(output.get("ranking")));
        int k = (int)plan.get("k");
        var gold = (List<?>)plan.get("relevant");
        var hits = new LinkedHashMap<Object,Integer>();
        for (int i=0; i<Math.min(k,ranking.size()); i++) {
            Object doc = ranking.get(i);
            if (gold.contains(doc)) hits.putIfAbsent(doc,i+1);
        }
        var ranks = List.copyOf(hits.values());
        var actual = Map.of("k",k,"total",gold.size(),"hits",ranks,"first",ranks.isEmpty() ? 0 : ranks.getFirst());
        boolean hit = !hits.isEmpty();
        check(assertions.size() == (semantic ? 2 : 1));
        check(assertions.contains(Map.of("rule","hit","expected",plan,"actual",actual,
                "passed",hit,"evidenceRef",receipt+"#/output/ranking")));
        if (!semantic) return Map.of("hit",hit);
        boolean support = supported(output.get("judge"),input.get("reference"));
        check(assertions.contains(Map.of("rule","support","expected",Map.of("rubric","support-v1","score",2),
                "actual",output.get("judge"),"passed",support,"evidenceRef",receipt+"#/output/judge")));
        return Map.of("hit",hit,"support",support);
    }
}
