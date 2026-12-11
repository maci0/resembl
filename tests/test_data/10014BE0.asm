; ---- 10014BE0 ----
?_2284:
    pop edi
    pop esi
    or eax, 0FFFFFFFFH
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2285: push ebx
    mov ebx, dword [esp+8H]
    push esi
    mov eax, dword [ebx]
    push edi
    test ah, 60H
    jz ?_2286
    push 1
    push ?_5359
    push 852
    push ?_5358
    call ?_0267
    mov eax, dword [esp+24H]
    push eax
    push ebx
    mov byte [eax], 2
    call ?_1110
    add esp, 24
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    pop esi
    dec eax
    pop ebx
    ret
