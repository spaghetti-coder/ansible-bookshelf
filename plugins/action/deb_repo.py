#!/usr/bin/python
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""deb_repo action plugin: deb822_repository + conditional apt cache update in one task."""

from __future__ import annotations

DOCUMENTATION = r"""
module: deb_repo
short_description: Manage a deb822 repository and refresh the apt cache on change
description:
  - Wrapper around M(ansible.builtin.deb822_repository).
  - Runs M(ansible.builtin.apt) with O(update_cache=true) only when the repository
    definition actually changed, unless O(update_cache=false).
  - C(changed) in the result reflects the repository definition change only, so the
    common pattern of installing packages with C(latest) after a repo change keeps working.
options:
  name:
    description: Repository name, as in M(ansible.builtin.deb822_repository).
    type: str
    required: true
  architectures:
    description: As in M(ansible.builtin.deb822_repository).
    type: list
    elements: str
  types:
    description: As in M(ansible.builtin.deb822_repository).
    type: list
    elements: str
  uris:
    description: As in M(ansible.builtin.deb822_repository).
    type: list
    elements: str
  suites:
    description: As in M(ansible.builtin.deb822_repository).
    type: list
    elements: str
  components:
    description: As in M(ansible.builtin.deb822_repository).
    type: list
    elements: str
  signed_by:
    description: As in M(ansible.builtin.deb822_repository).
    type: str
  state:
    description: As in M(ansible.builtin.deb822_repository).
    type: str
    default: present
    choices: [present, absent]
  update_cache:
    description: Run apt cache update when the repository definition changed.
    type: bool
    default: true
author:
  - home
"""

EXAMPLES = r"""
- name: Install docker repo
  deb_repo:
    name: docker-ce
    architectures: amd64
    types: deb
    uris: https://download.docker.com/linux/ubuntu
    suites: noble
    components: stable
    signed_by: https://download.docker.com/linux/ubuntu/gpg
    state: present
  register: docker_repo_state
"""

RETURN = r"""
changed:
  description: Whether the repository definition changed.
  returned: success
  type: bool
"""

from ansible.module_utils.common.arg_spec import ArgumentSpecValidator
from ansible.plugins.action import ActionBase

# Passthrough params mirror ansible.builtin.deb822_repository; no defaults there to keep
# deb822_repository's own defaults authoritative.
ARGUMENT_SPEC = dict(
  name=dict(type="str", required=True),
  architectures=dict(type="list", elements="str"),
  types=dict(type="list", elements="str"),
  uris=dict(type="list", elements="str"),
  suites=dict(type="list", elements="str"),
  components=dict(type="list", elements="str"),
  signed_by=dict(type="str"),
  state=dict(type="str", default="present", choices=["present", "absent"]),
  update_cache=dict(type="bool", default=True),
)


class ActionModule(ActionBase):
  def run(self, tmp=None, task_vars=None):
    result = super().run(tmp, task_vars)
    del tmp  # not used

    validation_result = ArgumentSpecValidator(ARGUMENT_SPEC).validate(
      self._templar.template(self._task.args)
    )
    if validation_result.errors.errors:
      result["failed"] = True
      result["msg"] = validation_result.errors.msg
      return result

    params = validation_result.validated_parameters
    update_cache = params.pop("update_cache")

    repo_args = {k: v for k, v in params.items() if v is not None}
    repo_args["install_python_debian"] = True

    repo_result = self._execute_module(
      module_name="ansible.builtin.deb822_repository",
      module_args=repo_args,
      task_vars=task_vars,
    )
    if repo_result.get("skipped") or repo_result.get("failed"):
      return repo_result

    if repo_result.get("changed") and update_cache and not self._task.check_mode:
      apt_result = self._execute_module(
        module_name="ansible.builtin.apt",
        module_args={"update_cache": True},
        task_vars=task_vars,
      )
      if apt_result.get("failed"):
        result.update(repo_result)
        result["failed"] = True
        result["msg"] = "Repository changed, but apt cache update failed: %s" % (
          apt_result.get("stderr") or apt_result.get("msg", "")
        )
        return result

    result.update(repo_result)
    return result
