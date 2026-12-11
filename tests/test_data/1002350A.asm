; ---- 1002350A ----
?_4840:
    mov edx, dword [esp+8H]
    mov eax, dword [esp+4H]
    test edx, edx
    push esi
    lea ecx, [edx-1H]
    jz ?_4842
?_4841: cmp byte [eax], 0
    jz ?_4842
    inc eax
    mov esi, ecx
    dec ecx
    test esi, esi
    jnz ?_4841
?_4842: cmp byte [eax], 0
    pop esi
    jnz ?_4843
    sub eax, dword [esp+4H]
    ret
