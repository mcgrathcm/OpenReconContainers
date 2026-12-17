#!/usr/bin/env bash
# Resolve the three General Template variants to their shared source/staged recipe.
RECIPE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

recipe_source() {
    case "$1" in
        general-template-reference|general-template-sysimage|general-template-deployment)
            printf '%s/containers/general-template\n' "$RECIPE_ROOT" ;;
        *) printf '%s/containers/%s\n' "$RECIPE_ROOT" "$1" ;;
    esac
}

recipe_directory() {
    case "$1" in
        general-template-reference|general-template-sysimage|general-template-deployment)
            printf '%s/build/recipes/%s\n' "$RECIPE_ROOT" "$1" ;;
        *) recipe_source "$1" ;;
    esac
}

recipe_parameters() {
    source "$(recipe_source "$1")/params.sh"
    case "$1" in
        general-template-reference|general-template-sysimage|general-template-deployment)
            export toolName="$1"
            export baseDockerImage="${toolName}:${version}"
            export localDockerImage="$baseDockerImage" ;;
    esac
}
