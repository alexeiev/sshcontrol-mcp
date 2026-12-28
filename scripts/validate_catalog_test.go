package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const textAction = `schema_version: 1
id: linux.disk_usage
effect: read
description: Mostra o uso do disco.
target: linux-lab
command: [df, -h]
`

const tableAction = `schema_version: 1
id: openshift.node_usage
effect: read
description: Mostra o uso de CPU.
target: cluster-lab
parameters:
  cpu_limit: {description: Limite de CPU em percentual., type: integer, min: 1, max: 100, default: 90}
command: [oc, {binding: context, flag: "--context"}, adm, top, nodes]
output:
  format: table
  fields:
    node: {column: NAME, type: string}
    cpu_percent: {column: "CPU(%)", type: percent, missing: ["<unknown>"]}
  highlight:
    field: cpu_percent
    operator: greater_than
    parameter: cpu_limit
`

const demoRole = "access: read_only\nhost: exemplo\n"
const tableRole = demoRole + "values:\n  context: cluster-exemplo\n"
const tableSample = "NAME CPU(%)\nworker-a 80%\nworker-b 81%\nworker-c <unknown>\n"

func TestValidateCatalogEntryInterpretsSamplesOffline(t *testing.T) {
	dir := t.TempDir()
	action := writeInput(t, dir, "action.yaml", textAction)
	role := writeInput(t, dir, "role.yaml", demoRole)
	got, err := validateCatalogEntry(action, role, nil)
	if err != nil {
		t.Fatal(err)
	}
	if got.ID != "linux.disk_usage" || got.Description != "Mostra o uso do disco." || got.Effect != "read" ||
		got.Sample != defaultSample || len(got.Result.Results) != 1 ||
		got.Result.Status != "ok" || got.Result.Results[0].Stdout != defaultSample {
		t.Fatalf("resultado inesperado: %+v", got)
	}

	action = writeInput(t, dir, "action.yaml", tableAction)
	role = writeInput(t, dir, "role.yaml", tableRole)
	sample := writeInput(t, dir, "stdout.txt", tableSample)
	parameters := writeInput(t, dir, "parameters.json", `{"cpu_limit":80}`)
	got, err = validateCatalogEntry(action, role, []string{sample, parameters})
	if err != nil {
		t.Fatal(err)
	}
	if got.Sample != tableSample || got.Result.Status != "partial" || len(got.Result.Results) != 1 {
		t.Fatalf("resultado tabular inesperado: %+v", got)
	}
	host := got.Result.Results[0]
	if len(host.Rows) != 3 || host.Rows[0]["highlighted"] != false ||
		host.Rows[1]["highlighted"] != true || len(host.Warnings) != 1 {
		t.Fatalf("linhas ou avisos incorretos: %+v", host)
	}
}

func TestValidateCatalogEntryRejectsInvalidInputs(t *testing.T) {
	cases := []struct {
		name       string
		action     string
		role       string
		sample     string
		parameters string
		want       string
	}{
		{name: "efeito implícito", action: strings.Replace(textAction, "effect: read\n", "", 1), role: demoRole, want: "declare effect"},
		{name: "escrita sem acesso", action: strings.Replace(textAction, "effect: read", "effect: write", 1), role: demoRole, want: "exige access: read_write"},
		{name: "seletor repetido", action: textAction, role: demoRole + "tags: [teste]\n", want: "exatamente um"},
		{name: "role com âncora", action: textAction, role: "access: read_only\nhost: &host exemplo\n", want: "âncoras"},
		{name: "binding sem valor", action: tableAction, role: demoRole, want: "requer values.context"},
		{name: "tabela sem amostra", action: tableAction, role: tableRole, want: "saída fictícia"},
		{name: "tabela sem dados", action: tableAction, role: tableRole, sample: "NAME CPU(%)\n", want: "sem linhas interpretáveis"},
		{name: "parâmetro repetido", action: tableAction, role: tableRole, sample: tableSample, parameters: `{"cpu_limit":90,"cpu_limit":80}`, want: "repetido"},
		{name: "parâmetro nulo", action: tableAction, role: tableRole, sample: tableSample, parameters: `{"cpu_limit":null}`, want: "inteiro"},
		{name: "JSON adicional", action: tableAction, role: tableRole, sample: tableSample, parameters: `{"cpu_limit":80} {}`, want: "objeto JSON"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			dir := t.TempDir()
			action := writeInput(t, dir, "action.yaml", tc.action)
			role := writeInput(t, dir, "role.yaml", tc.role)
			var inputs []string
			if tc.sample != "" {
				inputs = append(inputs, writeInput(t, dir, "stdout.txt", tc.sample))
			}
			if tc.parameters != "" {
				inputs = append(inputs, writeInput(t, dir, "parameters.json", tc.parameters))
			}
			if _, err := validateCatalogEntry(action, role, inputs); err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("esperava erro com %q, obtive %v", tc.want, err)
			}
		})
	}
}

func writeInput(t *testing.T, dir, name, content string) string {
	t.Helper()
	path := filepath.Join(dir, name)
	if err := os.WriteFile(path, []byte(content), 0600); err != nil {
		t.Fatal(err)
	}
	return path
}
