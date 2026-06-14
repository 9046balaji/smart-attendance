#!/bin/sh

# monitoring/entrypoint_prometheus.sh
# Entrypoint for Prometheus with config validation
# Based on: Production patterns from Google Cloud Monitoring

set -e

CONFIG_FILE="/prometheus/config/prometheus.yml"
ACTION="start"

# Parse arguments without consuming them, supporting --config.file=path and --config.file path
next_is_config=0
for arg in "$@"; do
    if [ "$next_is_config" -eq 1 ]; then
        CONFIG_FILE="$arg"
        next_is_config=0
        continue
    fi
    case "$arg" in
        --config.file=*)
            CONFIG_FILE="${arg#*=}"
            ;;
        --config.file)
            next_is_config=1
            ;;
        validate|verify-targets|rotate-data)
            ACTION="$arg"
            ;;
    esac
done

# Color output
log_info() {
    printf "[INFO] %s\n" "$1"
}

log_error() {
    printf "[ERROR] %s\n" "$1"
}

log_warn() {
    printf "[WARN] %s\n" "$1"
}

# Validate Prometheus configuration
validate_config() {
    if [ ! -f "$CONFIG_FILE" ]; then
        log_error "Config file not found: $CONFIG_FILE"
        return 1
    fi

    log_info "Validating Prometheus configuration..."
    
    # Use promtool if available (Prometheus 2.51.0+ includes it)
    if command -v promtool >/dev/null 2>&1; then
        if promtool check config "$CONFIG_FILE" > /tmp/promtool_output.txt 2>&1; then
            log_info "Configuration validation: PASSED"
            cat /tmp/promtool_output.txt
            return 0
        else
            log_error "Configuration validation: FAILED"
            cat /tmp/promtool_output.txt
            return 1
        fi
    else
        log_warn "promtool not found, skipping validation"
        return 0
    fi
}

# Check for config syntax errors using yaml parser
check_yaml_syntax() {
    log_info "Checking YAML syntax..."
    
    if command -v python3 >/dev/null 2>&1; then
        python3 -c "
import sys, yaml
try:
    with open('$CONFIG_FILE', 'r') as f:
        yaml.safe_load(f)
    print('YAML syntax: OK')
except Exception as e:
    print(f'YAML syntax error: {e}')
    sys.exit(1)
"
    fi
}

# Verify scrape targets are reachable (optional, can timeout)
verify_targets() {
    log_info "Verifying scrape targets connectivity (timeout: 5s per target)..."
    
    # Extract target hostnames from config robustly
    TARGETS=$(tr -d '[]",\'\'' ' < "$CONFIG_FILE" | grep -oE '[a-zA-Z0-9._-]+:[0-9]+' || true)
    
    if [ -z "$TARGETS" ]; then
        log_warn "No static targets found in config"
        return 0
    fi
    
    for target in $TARGETS; do
        host=$(echo "$target" | cut -d: -f1)
        port=$(echo "$target" | cut -d: -f2)
        
        # POSIX netcat check (replaces timeout /dev/tcp bash-ism)
        if nc -w 5 "$host" "$port" < /dev/null >/dev/null 2>&1; then
            log_info "Target reachable: $target"
        else
            log_warn "Target unreachable: $target (may be starting up)"
        fi
    done
}

# Rotate Prometheus data for fresh start (optional)
rotate_data() {
    log_warn "Rotating Prometheus data directory..."
    if [ -d "/prometheus/data" ]; then
        mv /prometheus/data "/prometheus/data.backup.$(date +%s)"
        mkdir -p /prometheus/data
        log_info "Data rotated: /prometheus/data.backup.* (keep last 3)"
        find /prometheus -maxdepth 1 -name "data.backup.*" -type d | sort -r | tail -n +4 | xargs rm -rf
    fi
}

case "$ACTION" in
    validate)
        validate_config
        check_yaml_syntax
        ;;
    verify-targets)
        verify_targets
        ;;
    rotate-data)
        rotate_data
        ;;
    start|*)
        validate_config
        check_yaml_syntax
        verify_targets
        log_info "Starting Prometheus..."
        exec /bin/prometheus "$@"
        ;;
esac
