; ---- 100147A6 ----
?_2248:
    pop edi
    or eax, 0FFFFFFFFH
    pop esi
    ret
    nop
    nop
    nop
    nop
?_2249: sub esp, 288
    push ebx
    mov ebx, dword [esp+128H]
    push ebp
    push esi
    mov eax, dword [ebx]
    push edi
    test ah, 40H
    jz ?_2250
    push 1
    push ?_5359
    push 666
    jmp ?_2251
?_2250: test ah, 20H
    jnz ?_2252
    push 1
    push ?_5359
    push 676
?_2251: push ?_5358
    call ?_0267
    mov eax, dword [esp+148H]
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
    pop ebp
    dec eax
    pop ebx
    add esp, 288
    ret
