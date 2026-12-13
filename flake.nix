{
        description = "Techem integration development shell";
        inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
        outputs = { nixpkgs, ... }: {
                devShells = nixpkgs.lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (
                        system:
                        let
                                pkgs = nixpkgs.legacyPackages.${system};
                        in
                        {
                                default = pkgs.mkShellNoCC {
                                        packages = [
                                                pkgs.python314
                                                pkgs.librsvg
                                                pkgs.uv
                                        ];
                                };
                        }
                );
        };
}
