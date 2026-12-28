// Valida actions e interpreta amostras no módulo Go fixado pela CI.
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"maps"
	"os"
	"regexp"
	"slices"
	"strings"
	"unicode/utf8"

	"github.com/alexeiev/sshControl/internal/actions"
	"gopkg.in/yaml.v3"
)

const (
	maxYAMLBytes  = 1 << 20
	maxInputBytes = 64 << 10
	defaultSample = "Saída sintética de exemplo.\n"
)

var bindingName = regexp.MustCompile(`^[a-z][a-z0-9_]{0,31}$`)

type catalogOutput struct {
	ID          string         `json:"id"`
	Description string         `json:"description"`
	Effect      string         `json:"effect"`
	Sample      string         `json:"sample"`
	Result      actions.Result `json:"result"`
}

func main() {
	args := os.Args[1:]
	if len(args) < 2 || len(args) > 4 {
		fmt.Fprintln(os.Stderr, "uso: catalog-validator <action.yaml> <role.yaml> [<stdout.txt> [<parameters.json>]]")
		os.Exit(2)
	}
	result, err := validateCatalogEntry(args[0], args[1], args[2:])
	if err == nil {
		err = json.NewEncoder(os.Stdout).Encode(result)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func validateCatalogEntry(actionPath, rolePath string, samplePaths []string) (catalogOutput, error) {
	actionData, err := readCatalogInput(actionPath, maxYAMLBytes)
	if err != nil {
		return catalogOutput{}, err
	}
	definition, err := actions.ReadDefinition(bytes.NewReader(actionData))
	if err != nil {
		return catalogOutput{}, fmt.Errorf("%s: %w", actionPath, err)
	}
	if definition.Effect != "read" && definition.Effect != "write" {
		return catalogOutput{}, fmt.Errorf("%s: declare effect: read ou effect: write", actionPath)
	}
	roleData, err := readCatalogInput(rolePath, maxYAMLBytes)
	if err != nil {
		return catalogOutput{}, err
	}
	if err := validateRole(roleData, definition); err != nil {
		return catalogOutput{}, fmt.Errorf("%s: %w", rolePath, err)
	}
	sample, err := loadSample(definition.Output.Format, samplePaths)
	if err != nil {
		return catalogOutput{}, err
	}
	var provided map[string]int
	if len(samplePaths) == 2 {
		provided, err = readParameters(samplePaths[1])
		if err != nil {
			return catalogOutput{}, fmt.Errorf("%s: %w", samplePaths[1], err)
		}
	}
	parameters, err := definition.ResolveParameters(provided)
	if err != nil {
		return catalogOutput{}, fmt.Errorf("%s: %w", definition.ID, err)
	}
	result := actions.EvaluateSample(definition.ID, definition.Output, parameters, strings.NewReader(sample))
	if result.Status != "ok" && result.Status != "partial" {
		reason := result.Status
		if len(result.Results) > 0 && result.Results[0].Error != "" {
			reason = result.Results[0].Error
		}
		return catalogOutput{}, fmt.Errorf("%s: amostra rejeitada: %s", definition.ID, reason)
	}
	return catalogOutput{
		ID: definition.ID, Description: definition.Description, Effect: definition.Effect,
		Sample: sample, Result: result,
	}, nil
}

func loadSample(format string, samplePaths []string) (string, error) {
	if len(samplePaths) == 0 || samplePaths[0] == "-" {
		if format == "table" {
			return "", errors.New("informe uma saída fictícia na seção Amostra do README para a action tabular")
		}
		return defaultSample, nil
	}
	data, err := readCatalogInput(samplePaths[0], maxInputBytes)
	if err != nil {
		return "", err
	}
	if len(bytes.TrimSpace(data)) == 0 {
		return "", fmt.Errorf("%s: a amostra deve conter uma saída fictícia", samplePaths[0])
	}
	return string(data), nil
}

func readCatalogInput(path string, limit int64) ([]byte, error) {
	info, err := os.Lstat(path)
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() {
		return nil, fmt.Errorf("%s: esperado um arquivo regular", path)
	}
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer func() { _ = file.Close() }()
	data, err := io.ReadAll(io.LimitReader(file, limit+1))
	if err != nil {
		return nil, err
	}
	if int64(len(data)) > limit {
		return nil, fmt.Errorf("%s: excede o limite de %d bytes", path, limit)
	}
	if !utf8.Valid(data) {
		return nil, fmt.Errorf("%s: esperado texto UTF-8", path)
	}
	return data, nil
}

func readParameters(path string) (map[string]int, error) {
	data, err := readCatalogInput(path, maxInputBytes)
	if err != nil {
		return nil, err
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	first, err := decoder.Token()
	if err != nil || first != json.Delim('{') || !json.Valid(data) {
		return nil, errors.New("esperado um objeto JSON com parâmetros inteiros")
	}
	parameters := make(map[string]int)
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return nil, err
		}
		name := token.(string)
		if _, exists := parameters[name]; exists {
			return nil, fmt.Errorf("parâmetro %q repetido", name)
		}
		var value *int
		if err := decoder.Decode(&value); err != nil || value == nil {
			return nil, fmt.Errorf("o parâmetro %q deve ser um inteiro", name)
		}
		parameters[name] = *value
	}
	return parameters, nil
}

func validateRole(source []byte, definition actions.Definition) error {
	decoder := yaml.NewDecoder(bytes.NewReader(source))
	var doc yaml.Node
	if err := decoder.Decode(&doc); err != nil {
		return err
	}
	var extra yaml.Node
	switch err := decoder.Decode(&extra); {
	case err == nil:
		return errors.New("esperado um único documento YAML")
	case !errors.Is(err, io.EOF):
		return err
	}
	if len(doc.Content) != 1 || doc.Content[0].Kind != yaml.MappingNode {
		return errors.New("a role deve ser um mapa YAML")
	}
	if err := checkNode(&doc); err != nil {
		return err
	}
	var role map[string]any
	if err := doc.Decode(&role); err != nil {
		return err
	}
	access, _ := role["access"].(string)
	if access != "read_only" && access != "read_write" {
		return errors.New("access deve ser read_only ou read_write")
	}
	if definition.Effect == "write" && access != "read_write" {
		return errors.New("effect: write exige access: read_write")
	}
	selectors := 0
	for _, field := range slices.Sorted(maps.Keys(role)) {
		value := role[field]
		switch field {
		case "host", "jump_host":
			if !nonBlank(value) {
				return fmt.Errorf("%s deve ser um texto não vazio e sem NUL", field)
			}
			if field == "host" {
				selectors++
			}
		case "hosts", "tags":
			if !textList(value, true) {
				return fmt.Errorf("%s deve ser uma lista não vazia de textos distintos", field)
			}
			selectors++
		case "exclude":
			exclusions, ok := value.(map[string]any)
			if !ok {
				return errors.New("exclude deve ser um mapa")
			}
			for _, key := range slices.Sorted(maps.Keys(exclusions)) {
				list := exclusions[key]
				if (key != "hosts" && key != "tags") || !textList(list, false) {
					return fmt.Errorf("exclude.%s inválido", key)
				}
			}
		case "values":
			values, ok := value.(map[string]any)
			if !ok {
				return errors.New("values deve ser um mapa")
			}
			for _, key := range slices.Sorted(maps.Keys(values)) {
				text := values[key]
				if !bindingName.MatchString(key) || !nonBlank(text) {
					return fmt.Errorf("values.%s: nome ou texto inválido", key)
				}
			}
		case "access":
			// Acesso validado acima com o efeito do índice.
		default:
			return fmt.Errorf("campo desconhecido %q", field)
		}
	}
	if selectors != 1 {
		return errors.New("a role deve declarar exatamente um entre host, hosts e tags")
	}
	values, _ := role["values"].(map[string]any)
	for _, argument := range definition.Command {
		if argument.Binding == "" {
			continue
		}
		value, ok := values[argument.Binding].(string)
		if !ok {
			return fmt.Errorf("a action requer values.%s na role", argument.Binding)
		}
		if argument.Flag == "" && strings.HasPrefix(value, "-") {
			return fmt.Errorf("values.%s começa com hífen e requer flag na action", argument.Binding)
		}
	}
	return nil
}

func checkNode(node *yaml.Node) error {
	if node.Anchor != "" || node.Kind == yaml.AliasNode {
		return fmt.Errorf("linha %d: âncoras e aliases YAML não são aceitos", node.Line)
	}
	switch {
	case node.Kind == yaml.DocumentNode:
	case node.Kind == yaml.MappingNode && node.ShortTag() == "!!map":
		for i := 0; i < len(node.Content); i += 2 {
			key := node.Content[i]
			if key.Kind != yaml.ScalarNode || key.ShortTag() != "!!str" {
				return fmt.Errorf("linha %d: a chave deve ser um texto", key.Line)
			}
		}
	case node.Kind == yaml.SequenceNode && node.ShortTag() == "!!seq":
	case node.Kind == yaml.ScalarNode && node.ShortTag() == "!!str":
	default:
		return fmt.Errorf("linha %d: valor YAML do tipo %q não é aceito em uma role", node.Line, node.ShortTag())
	}
	for _, child := range node.Content {
		if err := checkNode(child); err != nil {
			return err
		}
	}
	return nil
}

func nonBlank(value any) bool {
	text, ok := value.(string)
	return ok && strings.TrimSpace(text) != "" && !strings.ContainsRune(text, 0)
}

func textList(value any, requireItems bool) bool {
	items, ok := value.([]any)
	if !ok || (requireItems && len(items) == 0) {
		return false
	}
	seen := make(map[string]bool, len(items))
	for _, item := range items {
		if !nonBlank(item) {
			return false
		}
		text := item.(string)
		if seen[text] {
			return false
		}
		seen[text] = true
	}
	return true
}
