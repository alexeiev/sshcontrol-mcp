# Uso de CPU dos nós do OpenShift

Autor: [@alexeiev](https://github.com/alexeiev)

Requisitos: oc no host administrativo, contexto configurado e acesso de leitura às métricas dos nós.

A action atende ao pedido «Valida o uso nos nós do OpenShift de produção». Executa `oc --context=… adm top nodes` no host administrativo e consulta as métricas do cluster. Usa o percentual inteiro de CPU exibido pelo `oc` e destaca os nós com uso estritamente acima de `cpu_limit`, cujo padrão é 80.

O usuário SSH precisa ter acesso ao `oc` e à configuração do contexto no host administrativo. O cluster precisa ter métricas disponíveis e a identidade do contexto precisa ter acesso de leitura às estatísticas dos nós. O procedimento oficial do OpenShift 4.20 lista a permissão `cluster-reader` e as métricas instaladas como pré-requisitos. Confira se a versão do `oc` produz as colunas `NAME` e `CPU(%)` usadas pela action. [Documentação de nós do OpenShift 4.20](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/nodes/working-with-nodes)

## Vínculo local

Exemplo para `mcp_roles/openshift-prod.yaml` no perfil escolhido. Use em `host` o alias da máquina que executa `oc`. O campo `jump_host` é necessário quando a conexão usa um salto separado. O contexto referencia a configuração existente no host administrativo.

```yaml
access: read_only
host: ocp-admin-exemplo
jump_host: bastion-exemplo
values:
  kube_context: ocp-exemplo
```

## Histórico

### 1.0.0

- Primeira publicação. Consulta o uso de CPU dos nós com `oc adm top nodes` no contexto indicado pela role.
- Destaca os nós acima de 80% por padrão, aceita outro limite e sinaliza métricas indisponíveis.

## Amostra

```text
NAME       CPU(cores)  CPU(%)     MEMORY(bytes)  MEMORY(%)
worker-a   800m        80%        250Mi          10%
worker-b   810m        81%        250Mi          10%
worker-c   <unknown>   <unknown>  <unknown>      <unknown>
```
