; ---- 1000E140 ----
?_1558:
    sub esp, 16
    mov eax, dword [?_5380]
    push ebx
    push ebp
    mov ebp, dword [esp+1CH]
    push esi
    push edi
    mov ecx, dword [ebp+10H]
    mov dword [ebp+1AH], eax
    push ecx
    push ebp
    call ?_1389
    push eax
    lea edx, [esp+1CH]
    push 0
    push edx
    push 0
    mov dword [ebp+10H], eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1559
    push 1
    push ?_5305
    push 12091
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
