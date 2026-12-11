; ---- 1001751D ----
?_2659:
    mov edx, dword [ebp+8H]
    push edi
    mov eax, edx
    mov edi, dword [?_5668]
    and eax, 0FFH
    mov byte [esi], dl
    mov edx, dword [?_5380]
    add edi, eax
    lea ecx, [eax+eax*2]
    mov dword [ebp-0CH], eax
    shl ecx, 4
    add ecx, eax
    push eax
    push edx
    lea eax, [ebp-410H]
    lea ecx, [ecx+ecx*2]
    push ?_5429
    push eax
    lea ecx, [edi+ecx*4]
    mov dword [ebp-8H], ecx
    call ?_3039
    lea ecx, [ebp-410H]
    push 8
    push ecx
    push 4312
    push ?_5397
    call ?_0267
    mov edx, dword [?_5380]
    mov eax, dword [ebp+0CH]
    mov dword [esi+1H], edx
    mov edx, dword [?_5380]
    add esp, 32
    inc edx
    mov dword [?_5380], edx
    mov word [esi+25H], ax
    mov word [esi+27H], ax
    mov eax, 100
    mov dword [esi+3DH], eax
    mov dword [esi+45H], eax
    mov byte [esi+5CH], al
    lea eax, [esi+99H]
    or ecx, 0FFFFFFFFH
    mov edi, eax
    xor edx, edx
    mov word [esi+29H], bx
    mov dword [esi+2BH], ebx
    mov byte [esi+2FH], bl
    mov dword [esi+5DH], ebx
    mov dword [esi+61H], ebx
    mov dword [esi+30H], ebx
    mov dword [esi+39H], 32000
    mov dword [esi+41H], 2
    mov dword [esi+49H], 1065353216
    mov dword [esi+95H], ecx
    mov dword [edi], edx
    mov dword [ebp+8H], 48
    mov dword [edi+4H], edx
    mov dword [edi+8H], edx
    mov dword [edi+0CH], edx
    mov dword [esi+0A5H], ecx
    mov ecx, dword [eax]
    or ecx, 01H
    mov dword [eax], ecx
    lea eax, [esi+65H]
    mov dword [ebp-10H], eax
    mov edi, dword [ebp-10H]
    mov ebx, dword [ebp+8H]
    xor eax, eax
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_2660
    rep stosb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep stosd
?_2660: add ecx, ebx
    rep stosb
    mov eax, dword [ebp-8H]
    xor ebx, ebx
    mov dword [ebp+8H], ebx
    lea edi, [eax+23H]
?_2661: mov dx, word [edi]
    cmp dx, bx
    je ?_2667
    cmp dx, -1
    jz ?_2666
    mov ebx, dword [?_5693]
    mov eax, edx
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add ebx, ecx
    mov ecx, eax
    add ecx, ebx
    mov cl, byte [ecx]
    cmp cl, 2
    jz ?_2662
    cmp cl, 6
    jnz ?_2663
?_2662: mov dword [ebp-4H], 1
?_2663: test dh, 0FFFFFF80H
    jz ?_2665
    cmp cl, 2
    jz ?_2664
    cmp cl, 6
    jz ?_2664
    mov ecx, dword [ebp-4H]
    xor ebx, ebx
    cmp ecx, ebx
    jnz ?_2666
    mov edx, dword [esi+1H]
    push 1
    push eax
    push edx
    call ?_2524
    add esp, 12
    jmp ?_2666
?_2664: push eax
    push esi
    mov dword [ebp-4H], 1
    call ?_2723
    add esp, 8
?_2665: xor ebx, ebx
?_2666: mov eax, dword [ebp+8H]
    add edi, 2
    inc eax
    cmp eax, 64
    mov dword [ebp+8H], eax
    jl ?_2661
?_2667: mov eax, dword [esi+5DH]
    push 2
    push 4
    push 1
    push eax
    call ?_2482
    add esp, 16
    cmp eax, ebx
    pop edi
    jz ?_2670
?_2668:
    cmp word [eax], 253
    jnz ?_2669
    call ?_2461
    cmp eax, ebx
    jnz ?_2668
    jmp ?_2670
?_2669: mov cx, word [eax]
    mov word [esi+29H], cx
?_2670: push esi
    call ?_2688
    add esp, 4
    cmp eax, ebx
    jz ?_2671
    mov dx, word [eax]
    mov word [esi+29H], dx
?_2671: push esi
    call ?_2710
    add esp, 4
    test eax, eax
    jz ?_2672
    mov dword [esi+30H], 5000
?_2672: mov eax, dword [ebp-0CH]
    add eax, -4
    cmp eax, 73
    ja ?_2684
    xor ecx, ecx
    mov cl, byte [?_2687+eax]
    jmp near [?_2686+ecx*4]
?_2673: mov eax, dword [?_5628]
    lea edx, [esi+69H]
    mov dword [esi+69H], eax
    mov ecx, dword [?_5629]
    mov dword [edx+4H], ecx
    mov eax, dword [?_5630]
    mov dword [edx+8H], eax
    mov eax, dword [ebp+0CH]
    mov cx, word [?_5631]
    cmp ax, 65535
    mov word [edx+0CH], cx
    je ?_2680
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*8]
    lea edx, [eax+eax*4]
    mov eax, dword [?_5634+edx*4]
    mov dword [esi+65H], eax
    jmp ?_2684
?_2674: mov ecx, dword [esi+1H]
    push 1
    push 437
    push ecx
    call ?_2524
    add esp, 12
    cmp eax, ebx
    je ?_2684
    or ecx, 0FFFFFFFFH
    mov byte [eax+22H], bl
    mov byte [eax+1CH], cl
    mov byte [eax+1DH], cl
    mov dword [eax+1EH], ecx
    jmp ?_2684
?_2675: mov dword [esi+30H], 80000
    jmp ?_2684
?_2676: push ?_5428
    push 1536
    call ?_0640
    add esp, 8
    mov dword [esi+71H], eax
    xor eax, eax
?_2677: mov edx, dword [esi+71H]
    add eax, 24
    cmp eax, 1536
    mov byte [eax+edx-0BH], -1
    mov ecx, dword [esi+71H]
    mov dword [eax+ecx-4H], ebx
    jl ?_2677
?_2678: mov dword [esi+30H], 100
    mov dword [esi+49H], 1061997773
    jmp ?_2684
?_2679: mov dword [esi+65H], ebx
    mov word [esi+69H], bx
    mov word [esi+6BH], bx
    mov dword [esi+6DH], ebx
    jmp ?_2684
?_2680: mov dword [esi+65H], -1
    jmp ?_2684
?_2681: mov dword [esi+65H], 10
    mov dword [esi+69H], 3
    mov dword [esi+6DH], 5
    jmp ?_2684
?_2682: push esi
    call ?_1936
    push 3
    push esi
    mov dword [esi+65H], eax
    call ?_1931
    add esp, 12
    jmp ?_2684
?_2683: push ?_5343
    push 60
    call ?_0640
    mov dword [esi+65H], eax
    add esp, 8
    mov dword [eax], -1
?_2684: cmp byte [esi], 38
    jnz ?_2685
    mov word [esi+29H], 270
?_2685: push esi
    call ?_2649
    xor edx, edx
    mov dl, byte [esi]
    push edx
    call ?_2693
    push esi
    call ?_2642
    add esp, 12
    mov eax, esi
    pop esi
    pop ebx
    mov esp, ebp
    pop ebp
    ret
    nop
?_2686:
    dd ?_2673
    dd ?_2680
    dd ?_2681
    dd ?_2674
    dd ?_2676
    dd ?_2678
    dd ?_2679
    dd ?_2675
    dd ?_2682
    dd ?_2683
    dd ?_2684
?_2687: db 00H, 00H, 00H, 00H, 0AH, 0AH, 0AH, 01H
    db 01H, 01H, 02H, 02H, 02H, 0AH, 0AH, 0AH
    db 03H, 03H, 03H, 0AH, 0AH, 0AH, 0AH, 0AH
    db 0AH, 0AH, 04H, 05H, 05H, 0AH, 0AH, 0AH
    db 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH
    db 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH
    db 0AH, 06H, 06H, 06H, 0AH, 0AH, 0AH, 0AH
    db 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH, 0AH
    db 0AH, 0AH, 0AH, 07H, 08H, 08H, 08H, 09H
    db 09H, 09H, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_2688: push esi
    mov esi, dword [esp+8H]
    xor eax, eax
    push edi
    mov al, byte [esi]
    push eax
    call ?_2693
    xor ecx, ecx
    push esi
    mov cl, byte [esi]
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    lea edi, [eax+edx*4]
    call ?_2710
    add esp, 8
    test eax, eax
    jz ?_2689
    mov ecx, dword [esi+5DH]
    push 253
    push 0
    push 1
    push ecx
    call ?_2482
    add esp, 16
    pop edi
    pop esi
    ret
