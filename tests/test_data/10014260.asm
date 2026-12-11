; ---- 10014260 ----
?_2215:
    mov eax, dword [?_5755]
    mov ecx, dword [?_5758]
    push esi
    push edi
    push ?_5182
    push eax
    push ecx
    call ?_0926
    mov esi, eax
    xor edi, edi
    add esp, 12
    cmp esi, edi
    jnz ?_2216
    push 1
    push ?_5356
    push 4606
    push ?_5346
    call ?_0267
    mov edx, dword [?_5698]
    push edx
    call ?_0663
    add esp, 20
    mov dword [?_5698], edi
    xor eax, eax
    pop edi
    pop esi
    ret
