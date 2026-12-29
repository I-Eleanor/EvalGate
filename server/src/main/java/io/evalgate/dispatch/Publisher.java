package io.evalgate.dispatch;

import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.core.*;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.*;
import org.springframework.scheduling.annotation.*;
import io.evalgate.common.Json;
import io.evalgate.evaluation.Attempts;

@Configuration(proxyBeanMethods=false)
@EnableScheduling
@ConditionalOnProperty(name="evalgate.dispatch", havingValue="true")
class Publisher {
    private final Outbox outbox;
    private final RabbitTemplate rabbit;
    private final Json json;
    private final Attempts attempts;

    Publisher(Outbox outbox, RabbitTemplate rabbit, Json json, Attempts attempts) {
        this.outbox = outbox;
        this.rabbit = rabbit;
        this.json = json;
        this.attempts = attempts;
    }

    @Bean
    Declarables routes(@org.springframework.beans.factory.annotation.Value("${evalgate.worker-token}") String token) {
        if (token.isBlank()) throw new IllegalStateException("Dispatch requires WORKER_TOKEN");
        var exchange = new DirectExchange("evalgate.v1");
        var dead = new Queue("evalgate.execution.dlq.v1");
        var queue = QueueBuilder.durable("evalgate.execution.v1")
                .deadLetterExchange("").deadLetterRoutingKey(dead.getName()).build();
        return new Declarables(exchange, dead, queue,
                BindingBuilder.bind(queue).to(exchange).with("execution.run"));
    }

    @Scheduled(fixedDelay=15000)
    void reconcile() {
        attempts.reconcile();
    }

    @Scheduled(fixedDelay=500)
    void publish() {
        for (int i=0; i<32; i++) {
            var event = outbox.reserve();
            if (event == null) return;
            if (event.body() == null) continue;
            var correlation = new CorrelationData();
            var message = MessageBuilder.withBody(json.encode(event.body()).getBytes(StandardCharsets.UTF_8))
                    .setContentType("application/json").setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                    .setMessageId(Long.toString(event.id())).build();
            boolean sent = false;
            try {
                rabbit.send("evalgate.v1", "execution.run", message, correlation);
                sent = correlation.getFuture().get(5, TimeUnit.SECONDS).ack()
                        && correlation.getReturned() == null;
            } catch (InterruptedException stop) {
                Thread.currentThread().interrupt();
                return;
            } catch (Exception unavailable) {
                // An unknown outcome must be retried with the same message id.
            }
            outbox.finish(event, sent);
            var body = event.body();
            LoggerFactory.getLogger(Publisher.class).info(
                    "publish traceId={} taskId={} executionId={} messageId={} generation={} send={} confirmed={}",
                    body.get("traceId"), body.get("taskId"), body.get("executionId"), event.id(),
                    body.get("generation"), event.send(), sent);
            if (!sent) {
                return;
            }
        }
    }
}
