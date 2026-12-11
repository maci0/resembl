; ---- 10017260 ----
?_2629:
    and eax, 0FFH
    add eax, -30
    cmp eax, 47
    ja ?_2635
    xor ecx, ecx
    mov cl, byte [?_2641+eax]
    jmp near [?_2640+ecx*4]
?_2630: mov eax, dword [esi+71H]
    cmp eax, ebx
    jz ?_2631
    push eax
    call ?_0663
    add esp, 4
    mov dword [esi+71H], ebx
?_2631: mov dword [esi+71H], ebx
    jmp ?_2635
?_2632: mov edx, dword [esi+65H]
    push edx
    call ?_1966
    jmp ?_2634
?_2633: mov eax, dword [esi+65H]
    push eax
    call ?_0663
?_2634: add esp, 4
    mov dword [esi+65H], ebx
?_2635: mov eax, ?_5648
?_2636: cmp dword [eax+4H], esi
    jnz ?_2637
    mov dword [eax+4H], ebx
?_2637: cmp dword [eax], esi
    jnz ?_2638
    mov dword [eax], ebx
?_2638: add eax, 540
    cmp eax, ?_5660
    jl ?_2636
    mov ecx, dword [esi+5DH]
    lea eax, [esi+5DH]
    cmp ecx, ebx
    jz ?_2639
    push eax
    call ?_2520
    add esp, 4
?_2639: mov byte [esi], bl
    pop esi
    xor eax, eax
    pop ebx
    ret
    nop
?_2640:
    dd ?_2630
    dd ?_2632
    dd ?_2633
    dd ?_2635
?_2641: db 00H, 03H, 03H, 03H, 03H, 03H, 03H, 03H
    db 03H, 03H, 03H, 03H, 03H, 03H, 03H, 03H
    db 03H, 03H, 03H, 03H, 03H, 03H, 03H, 03H
    db 03H, 03H, 03H, 03H, 03H, 03H, 03H, 03H
    db 03H, 03H, 03H, 03H, 03H, 03H, 03H, 03H
    db 03H, 03H, 01H, 01H, 01H, 02H, 02H, 02H
    db 90H, 90H, 90H, 90H, 90H, 90H, 90H, 90H
?_2642: push ecx
    push ebx
    push ebp
    mov ebp, dword [esp+10H]
    push esi
    push edi
    mov edi, ?_5378
    mov dword [esp+10H], edi
?_2643: mov al, byte [ebp]
    mov cl, byte [edi-1H]
    cmp al, cl
    jne ?_2648
    mov ecx, dword [ebp+5DH]
    push 255
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    mov esi, eax
    add esp, 20
    test esi, esi
    jnz ?_2644
    mov edx, dword [ebp+1H]
    push 1
    push 255
    push edx
    call ?_2524
    mov esi, eax
    add esp, 12
    test esi, esi
    jz ?_2647
?_2644: mov ebx, 10
?_2645: mov ax, word [edi]
    test ax, ax
    jz ?_2646
    and eax, 0FFFFH
    push eax
    mov eax, dword [esi+14H]
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jnz ?_2646
    mov edx, dword [esi+2H]
    xor ecx, ecx
    mov cx, word [edi]
    push 2
    push ecx
    push edx
    call ?_2524
    add esp, 12
?_2646: add edi, 2
    dec ebx
    jnz ?_2645
    mov edi, dword [esp+10H]
    jmp ?_2648
?_2647: push 1
    push ?_5427
    push 4223
    push ?_5397
    call ?_0267
    add esp, 16
?_2648: add edi, 21
    cmp edi, ?_5379
    mov dword [esp+10H], edi
    jl ?_2643
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
    nop
