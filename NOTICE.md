# AnkiMarkdown

SPDX-License-Identifier: AGPL-3.0-or-later

You may redistribute and modify the original AnkiMarkdown code and documentation under the GNU Affero General Public License as published by the Free Software Foundation, either version 3 of the License or, at your option, any later version.

AnkiMarkdown is provided without any warranty, including the implied warranties of merchantability or fitness for a particular purpose. The [LICENSE](LICENSE) file contains the complete, unmodified [GNU AGPL v3 text](https://www.gnu.org/licenses/agpl-3.0.txt). [Third-party materials](THIRD_PARTY.md) retain their own licenses and attributions.

## Corresponding source

For a release build, look beside the installer for `AnkiMarkdown-<version>-source.zip`. Use the `human_version` in the installer's `manifest.json` if the installer was renamed. The source archive contains the project files from the same Git commit, including the build script, dependency lockfile, tests and README. Extract it and follow **Build from source** in the README.

The installer also contains the bundled Python sources in `vendor/` and their notices in `licenses/`. The source archive's `uv.lock` identifies the original distributions and their hashes. If you redistribute a build, provide its matching source alongside it.
