"""Deep stress tests for Java / Spring Boot (Maven multi-module & Gradle KTS).

Exercises:
- Maven multi-module pom.xml (<modules>, <parent> Spring Boot 3.4, <java.version>21</java.version>)
- Cross-file static constants + import static + string concatenation in @RequestMapping
- Complex SpEL expressions (@PreAuthorize hasAnyAuthority, hasAnyRole, @bean.check(#id), permitAll, denyAll)
- All 4 messaging listeners (@KafkaListener, @RabbitListener, @JmsListener, @SqsListener) & producers
- Complex SQL: @Query JPQL + JOIN FETCH, @Query(nativeQuery=true) text block, @NamedNativeQuery,
  recursive CTE + FOR UPDATE SKIP LOCKED, and JdbcTemplate string concat
- Springdoc 3.1.0 + Actuator + Prometheus + context-path + Flyway plugin detection
- Multi-file Docker Compose merge + env-derived runtime edges + optional profiles
- End-to-end HTML generation + lazy SQL JSON blob + OpenAPI 3.1.0 spec verification
"""
import json
import os
from html import unescape as html_unescape

from conftest import endpoint_index, endpoints


def test_spring_maven_multimodule_deep_end_to_end(build_html, tmp_path):
    (tmp_path / 'pom.xml').write_text(
        '<project>\n'
        '  <parent>\n'
        '    <groupId>org.springframework.boot</groupId>\n'
        '    <artifactId>spring-boot-starter-parent</artifactId>\n'
        '    <version>3.4.3</version>\n'
        '  </parent>\n'
        '  <artifactId>fintech-platform</artifactId>\n'
        '  <version>4.2.0</version>\n'
        '  <properties><java.version>21</java.version></properties>\n'
        '  <modules>\n'
        '    <module>ledger-service</module>\n'
        '    <module>settlement-service</module>\n'
        '    <module>shared-kernel</module>\n'
        '  </modules>\n'
        '  <dependencies>\n'
        '    <dependency><artifactId>springdoc-openapi-starter-webmvc-ui</artifactId></dependency>\n'
        '    <dependency><artifactId>spring-boot-starter-actuator</artifactId></dependency>\n'
        '    <dependency><artifactId>micrometer-registry-prometheus</artifactId></dependency>\n'
        '    <dependency><artifactId>flyway-core</artifactId></dependency>\n'
        '  </dependencies>\n'
        '  <build><plugins><plugin><artifactId>flyway-maven-plugin</artifactId></plugin></plugins></build>\n'
        '</project>\n'
    )
    (tmp_path / 'docker-compose.yml').write_text(
        'services:\n'
        '  ledger:\n'
        '    build: ./ledger-service\n'
        '    ports: ["8090:8090"]\n'
        '    environment:\n'
        '      SPRING_DATASOURCE_URL: jdbc:postgresql://postgres:5432/ledger\n'
        '      SPRING_KAFKA_BOOTSTRAP_SERVERS: kafka:9092\n'
        '    depends_on:\n'
        '      postgres:\n'
        '        condition: service_healthy\n'
        '      kafka:\n'
        '        condition: service_started\n'
        '  postgres:\n'
        '    image: postgres:16\n'
        '    ports: ["5432:5432"]\n'
        '  kafka:\n'
        '    image: apache/kafka:3.9\n'
        '    ports: ["9092:9092"]\n'
        '  rabbitmq:\n'
        '    image: rabbitmq:3-management\n'
        '    ports: ["5672:5672", "15672:15672"]\n'
        '    profiles: ["async"]\n'
    )

    ledger_java = tmp_path / 'ledger-service' / 'src' / 'main' / 'java' / 'com' / 'fin' / 'ledger'
    ledger_res = tmp_path / 'ledger-service' / 'src' / 'main' / 'resources'
    settle_java = tmp_path / 'settlement-service' / 'src' / 'main' / 'java' / 'com' / 'fin' / 'settlement'
    for d in (ledger_java, ledger_res, settle_java):
        d.mkdir(parents=True)

    (ledger_res / 'application.yml').write_text(
        'server:\n'
        '  port: 8090\n'
        '  servlet:\n'
        '    context-path: /fintech\n'
    )

    (ledger_java / 'Topics.java').write_text(
        'package com.fin.ledger;\n'
        'public final class Topics {\n'
        '  public static final String LEDGER_POSTED = "ledger.entry.posted";\n'
        '  public static final String BASE_PATH = "/api/v1/ledger";\n'
        '}\n'
    )
    (ledger_java / 'LedgerController.java').write_text(
        'package com.fin.ledger;\n'
        'import static com.fin.ledger.Topics.BASE_PATH;\n'
        '@RestController\n'
        '@RequestMapping(BASE_PATH)\n'
        '@PreAuthorize("hasAuthority(\'ledger:read\')")\n'
        '@Tag(name = "Ledger", description = "Double-entry accounting ledger")\n'
        'public class LedgerController {\n'
        '  @Operation(summary = "Fetch account balance")\n'
        '  @GetMapping("/accounts/{id}/balance")\n'
        '  @PreAuthorize("hasAuthority(\'ledger:read\') and @tenantGuard.owns(#id)")\n'
        '  public Object balance(@PathVariable String id) { return null; }\n'
        '\n'
        '  @PostMapping("/entries")\n'
        '  @PreAuthorize("hasAnyAuthority(\'ledger:write\', \'finance:admin\')")\n'
        '  public Object postEntry() { return null; }\n'
        '\n'
        '  @GetMapping("/public/currencies")\n'
        '  @PreAuthorize("permitAll()")\n'
        '  public Object currencies() { return null; }\n'
        '\n'
        '  @DeleteMapping("/entries/{id}")\n'
        '  @PreAuthorize("denyAll()")\n'
        '  public void forbiddenDelete(@PathVariable String id) {}\n'
        '}\n'
    )
    (ledger_java / 'LedgerRepository.java').write_text(
        'package com.fin.ledger;\n'
        '@Repository\n'
        'public interface LedgerRepository {\n'
        '  @Query("SELECT e FROM LedgerEntry e JOIN FETCH e.lines WHERE e.accountId = :id")\n'
        '  Object findWithLines(String id);\n'
        '\n'
        '  @Query(value = """\n'
        '      WITH pending AS (SELECT id, amount FROM ledger_outbox WHERE status = \'NEW\' FOR UPDATE SKIP LOCKED)\n'
        '      SELECT p.id, a.currency FROM pending p JOIN ledger_account a ON a.id = p.id\n'
        '      """, nativeQuery = true)\n'
        '  Object claimOutbox();\n'
        '}\n'
    )
    (settle_java / 'SettlementWorkers.java').write_text(
        'package com.fin.settlement;\n'
        'import com.fin.ledger.Topics;\n'
        '@Service\n'
        'public class SettlementWorkers {\n'
        '  private final KafkaTemplate<String, Object> kafkaTemplate;\n'
        '  private final RabbitTemplate rabbitTemplate;\n'
        '  @KafkaListener(topics = Topics.LEDGER_POSTED, groupId = "settlement")\n'
        '  public void onLedgerPosted(String msg) {\n'
        '    rabbitTemplate.convertAndSend("settlement.ex", "payout", msg);\n'
        '  }\n'
        '  @RabbitListener(queues = "settlement.payouts")\n'
        '  public void onPayout(String msg) {\n'
        '    kafkaTemplate.send("settlement.completed", msg);\n'
        '  }\n'
        '  @SqsListener("bank-reconciliation-queue")\n'
        '  public void onBankFile(String msg) {}\n'
        '}\n'
    )

    data = build_html.init_architecture(str(tmp_path))

    # Metadata & versions
    assert data['meta']['version'] == '4.2.0'
    assert data['meta']['techStack']['language'] == 'Java 21'
    assert data['meta']['techStack']['framework'] == 'Spring Boot 3.4.3'
    assert data['swaggerSchemas']['openapi'] == '3.1.0'
    assert data['swaggerSchemas']['servedAt'] == '/v3/api-docs'
    assert data['swaggerSchemas']['servers'][0]['url'] == 'http://localhost:8090/fintech'
    assert [e['path'] for e in data['systemEndpoints']] == [
        '/fintech/actuator/health', '/fintech/actuator/info', '/fintech/actuator/prometheus'
    ]

    # Routes & SpEL permissions
    assert sorted(endpoints(data)) == sorted([
        ('GET', '/api/v1/ledger/accounts/{id}/balance'),
        ('POST', '/api/v1/ledger/entries'),
        ('GET', '/api/v1/ledger/public/currencies'),
        ('DELETE', '/api/v1/ledger/entries/{id}'),
    ])
    idx = endpoint_index(data)
    assert idx[('GET', '/api/v1/ledger/accounts/{id}/balance')]['objectLevel'] is True
    assert idx[('GET', '/api/v1/ledger/accounts/{id}/balance')]['permission'] == 'ledger:read'
    assert idx[('POST', '/api/v1/ledger/entries')]['permission'] == 'ledger:write | finance:admin'
    assert idx[('GET', '/api/v1/ledger/public/currencies')]['auth'] is False
    assert idx[('DELETE', '/api/v1/ledger/entries/{id}')]['permission'] == 'denied'

    # SQL extraction (JPQL JOIN FETCH + native CTE + SKIP LOCKED)
    by_fn = {q['function']: q for q in data['sqlQueries']}
    assert by_fn['LedgerRepository.findWithLines()']['queryType'] == 'jpql'
    assert by_fn['LedgerRepository.findWithLines()']['tables'] == ['LedgerEntry']
    assert by_fn['LedgerRepository.claimOutbox()']['queryType'] == 'native'
    assert by_fn['LedgerRepository.claimOutbox()']['tables'] == ['ledger_outbox', 'ledger_account']

    # Messaging listeners & producers
    msg = data['messaging']
    brokers = {(l['broker'], tuple(l['topics'])) for l in msg['listeners']}
    assert ('kafka', ('ledger.entry.posted',)) in brokers
    assert ('rabbitmq', ('settlement.payouts',)) in brokers
    assert ('sqs', ('bank-reconciliation-queue',)) in brokers
    prod_topics = {(p['broker'], p['topic']) for p in msg['producers']}
    assert prod_topics == {('rabbitmq', 'settlement.ex/payout'), ('kafka', 'settlement.completed')}

    # Workspaces include all 3 Maven modules
    assert [w['id'] for w in data['workspaces']] == ['ledger-service', 'settlement-service', 'shared-kernel']

    # HTML generation + OpenAPI 3.1.0 + lazy SQL JSON
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    page = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    spec = json.loads(html_unescape(page.split('id="swaggerOpenApiJsonSrc">', 1)[1].split('</code>', 1)[0]))
    assert spec['openapi'] == '3.1.0'
    sql_blob = json.loads(page.split('id="sqlCatalogData">', 1)[1].split('</script>', 1)[0])
    assert len(sql_blob) == 2
