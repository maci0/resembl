; ---- 1000353E ----
?_0260:
    mov eax, dword [?_5512]
    test eax, eax
    jz ?_0259
    test al, 0FH
    jz ?_0261
    mov eax, dword [esp+0CH]
    mov ecx, dword [esp+8H]
    mov edx, dword [esp+4H]
    push eax
    push ecx
    push edx
    push ?_5107
    push ?_5787
    call ?_3039
    add esp, 20
    mov eax, dword [?_5512]
?_0261: test al, 0DH
    jz ?_0262
    push 1
    push eax
    push ?_5787
    call ?_0154
    mov eax, dword [?_5512]
    add esp, 12
?_0262: test al, 02H
    jz ?_0259
    mov eax, dword [?_5788]
    push 292
    push ?_5106
    push ?_5787
    push eax
    call near [imp_MessageBoxA]
    cmp eax, 6
    jnz ?_0259
    call near [?_5510]
    push 15
    call ?_3085
    nop
    nop
    nop
    nop
    nop
?_0263: mov eax, dword [?_5510]
    push esi
    test eax, eax
    jnz ?_0264
    push 65584
    push ?_5109
    push ?_5108
    push 0
    call near [imp_MessageBoxA]
    pop esi
    ret
