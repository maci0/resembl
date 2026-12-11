; ---- 10014C6C ----
?_2289:
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    mov ecx, 21
    lea eax, [eax+eax*8]
    lea esi, [?_5769+eax*4]
    rep movsd
    movsw
    movsb
    jmp ?_2288
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2290: push ebx
    mov ebx, dword [esp+8H]
    push esi
    push edi
    mov eax, dword [ebx]
    test ah, 60H
    jz ?_2291
    push 1
    push ?_5359
    push 891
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
