{ ... }:
{
  homeManager.development =
    { pkgs, ... }:
    {
      home.packages = with pkgs; [
        codex
        gh
        gcc
        tree-sitter
        lazygit
        rtk
        ast-grep
        uv
        ruff
        nixd
        pyright
        typescript-language-server
        lua-language-server
      ];
    }
  ;
}
