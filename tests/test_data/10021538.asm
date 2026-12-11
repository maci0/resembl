; ---- 10021538 ----
?_4442:
    mov eax, dword [esp+8H]
    push esi
    push 32
    cdq
    pop ecx
    idiv ecx
    push 31
    mov esi, eax
    mov eax, dword [esp+10H]
    cdq
    idiv ecx
    pop ecx
    mov eax, dword [esp+8H]
    sub ecx, edx
    or edx, 0FFFFFFFFH
    shl edx, cl
    not edx
    test dword [eax+esi*4], edx
    jnz ?_4445
    inc esi
    cmp esi, 3
    jge ?_4444
    lea eax, [eax+esi*4]
?_4443: cmp dword [eax], 0
    jnz ?_4445
    inc esi
    add eax, 4
    cmp esi, 3
    jl ?_4443
?_4444: push 1
    pop eax
    pop esi
    ret
