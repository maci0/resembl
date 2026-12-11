; ---- 10014AE7 ----
?_2274:
    pop edi
    or eax, 0FFFFFFFFH
    pop esi
    ret
    nop
    nop
    nop
?_2275: push ebx
    push esi
    push edi
    mov edi, dword [esp+10H]
    mov eax, dword [edi]
    test ah, 60H
    jz ?_2276
    push 1
    push ?_5359
    push 797
    push ?_5358
    call ?_0267
    mov eax, dword [esp+24H]
    push eax
    push edi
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
