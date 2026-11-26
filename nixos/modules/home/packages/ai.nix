{ inputs, ... }:
let
  mkHermesPatched =
    system:
    let
      hermesInput = inputs.hermes-agent;
      hermesPkgs = hermesInput.inputs.nixpkgs.legacyPackages.${system};
      baseHermes = hermesInput.packages.${system}.messaging;
      python = baseHermes.python;

      # Rebuild only the hermes-agent wheel and its sealed uv2nix venv against
      # the upstream flake's own locked nixpkgs/uv2nix/pyproject-nix inputs so
      # all third-party wheels stay bit-for-bit cached and cron/scheduler.py is
      # patched directly in the package source. That way every consumer —
      # including hermes-gateway.service running `python3.14 -I` directly from
      # the venv store path — imports the patched scheduler with no PYTHONPATH
      # wrapper.
      workspace = hermesInput.inputs.uv2nix.lib.workspace.loadWorkspace {
        workspaceRoot = baseHermes.hermesNpmLib.pythonSrc;
      };
      overlay = workspace.mkPyprojectOverlay {
        sourcePreference = "wheel";
      };
      pythonSet =
        (hermesPkgs.callPackage hermesInput.inputs.pyproject-nix.build.packages {
          inherit python;
        }).overrideScope
          (
            hermesPkgs.lib.composeManyExtensions [
              hermesInput.inputs.pyproject-build-systems.overlays.default
              overlay
              (
                _final: prev: {
                  hermes-agent = prev.hermes-agent.overrideAttrs (old: {
                    HERMES_NIX_BUILD = "1";
                    postPatch = (old.postPatch or "") + ''
                      ${python}/bin/python3 ${./patches/apply_cron_fallback_patch.py} cron/scheduler.py
                      ${python}/bin/python3 ${./patches/apply_failover_hop_limit_patch.py} agent/turn_iteration_prep.py
                    '';
                  });
                }
              )
            ]
          );

      patchedVenv = pythonSet.mkVirtualEnv "hermes-agent-env" {
        hermes-agent = [
          "all"
          "messaging"
        ];
      };

      patchedAgentInputsFile = hermesPkgs.writeText "hermes-agent-inputs.json" (
        builtins.replaceStrings
          [ (toString baseHermes.hermesVenv) ]
          [ (toString patchedVenv) ]
          baseHermes.agentInputsFile.drvAttrs.text
      );
    in
    baseHermes.overrideAttrs (old: {
      installPhase =
        builtins.replaceStrings
          [ (toString baseHermes.agentInputsFile) ]
          [ (toString patchedAgentInputsFile) ]
          old.installPhase;
      doInstallCheck = true;
      installCheckPhase = ''
        runHook preInstallCheck
        "${patchedVenv}/bin/python3" -I ${./patches/test_cron_fallback_patch.py}
        runHook postInstallCheck
      '';
      passthru = (old.passthru or { }) // {
        hermesVenv = patchedVenv;
        agentInputsFile = patchedAgentInputsFile;
      };
    });
in
{
  homeManager.ai =
    { pkgs, ... }:
    let
      hermesPatched = mkHermesPatched pkgs.stdenv.hostPlatform.system;
    in
    {
      home.packages = [
        inputs.claude-code-nix.packages.${pkgs.stdenv.hostPlatform.system}.default
        inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.antigravity-cli
        inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.opencode
        hermesPatched
      ];
      home.file.".local/bin/hermes" = {
        executable = true;
        force = true;
        text = ''
          #!${pkgs.runtimeShell}
          exec ${hermesPatched}/bin/hermes "$@"
        '';
      };
    };
}
