package io.evalgate.evaluation;

import io.evalgate.catalog.Rag;
import io.evalgate.common.Problem;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RagTest {
    final Map<String,Object> input = Map.of("left",List.of("A","A","B"),"right",List.of(),"source","lab",
            "depth",3,"question","why","reference","fact","leftAnswer","fact","rightAnswer","fact");
    final Map<String,Object> plan = Map.of("k",2,"relevant",List.of("B"));

    @Test void invalidInputs() {
        for (Object k : List.of(0,true,4,2.0)) {
            assertThrows(Problem.class, () -> Rag.validate(input,Map.of("k",k,"relevant",List.of())));
        }
        for (var ids : List.of(List.of("A","A"),List.of("secret"),List.of(1))) {
            assertThrows(Problem.class, () -> Rag.validate(input,Map.of("k",2,"relevant",ids)));
        }
    }

    @Test void judgeCannotOverrideCutoffOrForgeReferences() {
        var judge = new HashMap<String,Object>(Map.of("rubric","support-v1","quote","fact","score",2,"reason","complete"));
        var output = Map.of("ranking",input.get("left"),"judge",judge);
        var actual = new HashMap<String,Object>(Map.of("k",2,"first",0,"total",1,"hits",List.of()));
        var hard = new HashMap<String,Object>(Map.of("rule","hit","expected",plan,"actual",actual,
                "passed",false,"evidenceRef","id#/output/ranking"));
        Map<String,Object> support = Map.of("rule","support","expected",Map.of("rubric","support-v1","score",2),
                "actual",judge,"passed",true,"evidenceRef","id#/output/judge");
        List<Map<String,Object>> checks = List.of(hard,support);
        assertEquals(Map.of("hit",false,"support",true),Rag.verify(input,plan,"left",output,"id",checks));
        assertThrows(Problem.class, () -> Rag.verify(input,plan,"right",output,"id",checks));
        assertThrows(Problem.class, () -> Rag.verify(input,plan,"left",output,"other",checks));
        assertThrows(Problem.class, () -> Rag.verify(input,plan,"left",output,"id",List.of(support)));
        hard.put("passed",true);
        assertThrows(Problem.class, () -> Rag.verify(input,plan,"left",output,"id",checks));
        hard.put("passed",false);
        for (Object score : List.of(true,2.0,-1,3,"A","2")) {
            judge.put("score",score);
            assertThrows(Problem.class, () -> Rag.verify(input,plan,"left",output,"id",checks));
        }
        judge.put("score",2);
        judge.remove("quote");
        assertThrows(Problem.class, () -> Rag.verify(input,plan,"left",output,"id",checks));
    }
}
