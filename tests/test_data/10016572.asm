; ---- 10016572 ----
?_2495:
    mov eax, dword [esp+8H]
    test eax, eax
    jnz ?_2494
    pop ebx
    ret
?_2496:
    dd ?_2485
    dd ?_2486
    dd ?_2492
    dd ?_2487
    dd ?_2488
    dd ?_2489
    dd ?_2490
    dd ?_2491
ALIGN 8
?_2497: mov ecx, dword [?_5669]
    xor eax, eax
    xor edx, edx
?_2498: cmp edx, 20488
    jge ?_2501
    cmp word [ecx], 0
    jz ?_2499
    inc edx
    add ecx, 67
    jmp ?_2500
?_2499: mov eax, ecx
?_2500: test eax, eax
    jz ?_2498
?_2501: ret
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
