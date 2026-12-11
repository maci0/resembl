; ---- 100167E1 ----
?_2528:
    mov eax, dword [esp+10H]
    cmp eax, ebx
    jz ?_2529
    lea edi, [eax+5DH]
    jmp ?_2531
?_2529: mov eax, dword [esp+14H]
    cmp eax, ebx
    jz ?_2530
    lea edi, [eax+14H]
    jmp ?_2531
?_2530: mov eax, dword [esp+18H]
    cmp eax, ebx
    jz ?_2526
    lea edi, [eax+178H]
?_2531: cmp edi, ebx
    jz ?_2536
    mov eax, dword [edi]
    cmp eax, ebx
    jz ?_2534
?_2532: mov ebp, eax
    mov eax, dword [eax+3FH]
    cmp eax, ebx
    jnz ?_2532
    call ?_2497
    mov esi, eax
    cmp esi, ebx
    jnz ?_2533
    push 1
    push ?_5420
    push 3284
    jmp ?_2525
?_2533: mov dword [ebp+3FH], esi
    jmp ?_2536
?_2534: call ?_2497
    mov esi, eax
    cmp esi, ebx
    jnz ?_2535
    push 1
    push ?_5420
    push 3293
    jmp ?_2525
?_2535: mov dword [edi], esi
?_2536: mov ebp, dword [esp+428H]
    mov ecx, dword [?_5693]
    mov eax, ebp
    mov edx, ebp
    shl eax, 6
    add ecx, eax
    mov eax, ebp
    add eax, ecx
    mov word [esi], bp
    mov dword [esp+1CH], eax
    mov eax, dword [?_5380]
    and edx, 0FFFFH
    lea ecx, [esp+20H]
    push edx
    push eax
    push ?_5419
    push ecx
    call ?_3039
    lea edx, [esp+30H]
    push 8
    push edx
    push 3310
    push ?_5397
    call ?_0267
    mov eax, dword [?_5380]
    add esp, 32
    mov dword [esi+2H], eax
    mov edx, dword [?_5380]
    mov eax, dword [esp+10H]
    inc edx
    cmp eax, ebx
    mov dword [?_5380], edx
    jz ?_2537
    mov ecx, dword [eax+1H]
    mov dword [esi+0AH], ecx
    jmp ?_2539
?_2537: mov eax, dword [esp+14H]
    cmp eax, ebx
    jz ?_2538
    mov edx, dword [eax+0AH]
    mov dword [esi+0AH], edx
    jmp ?_2539
?_2538: mov eax, dword [esp+18H]
    cmp eax, ebx
    jz ?_2539
    mov eax, dword [eax+4H]
    mov dword [esi+0AH], eax
?_2539: mov ecx, dword [esp+424H]
    mov edx, dword [esp+42CH]
    mov dword [esi+6H], ecx
    mov dword [esi+0EH], edx
    mov byte [esi+12H], 100
    mov byte [esi+13H], 0
    mov dword [esi+14H], ebx
    mov dword [esi+3FH], ebx
    mov ecx, dword [?_5539]
    lea ebx, [esi+1CH]
    inc ecx
    xor eax, eax
    mov dword [?_5539], ecx
    mov ecx, 7
    mov edi, ebx
    cmp ebp, 352
    rep stosd
    stosw
    stosb
    jg ?_2554
    je ?_2553
    lea eax, [ebp-0B8H]
    cmp eax, 166
    ja ?_2557
    xor ecx, ecx
    mov cl, byte [?_2561+eax]
    jmp near [?_2560+ecx*4]
?_2540: or eax, 0FFFFFFFFH
    mov dword [ebx], eax
    mov dword [esi+20H], eax
    mov dword [esi+24H], eax
    mov edx, dword [?_5628]
    dec edx
    mov dword [esi+28H], edx
    jmp ?_2557
?_2541: or eax, 0FFFFFFFFH
    mov dword [ebx], eax
    mov dword [esi+20H], eax
    mov dword [esi+24H], eax
    mov dword [esi+28H], eax
    jmp ?_2557
?_2542: mov byte [ebx], 6
    jmp ?_2557
?_2543: mov ecx, dword [esp+10H]
    test ecx, ecx
    jz ?_2544
    xor eax, eax
    mov ax, word [ecx+27H]
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5634+eax*4]
    mov dword [esi+0AH], ecx
    jmp ?_2546
?_2544: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_2545
    push eax
    call ?_2957
    mov edx, dword [eax+4H]
    add esp, 4
    mov dword [esi+0AH], edx
    jmp ?_2546
?_2545: mov eax, dword [esp+18H]
    test eax, eax
    jz ?_2546
    mov eax, dword [eax+4H]
    mov dword [esi+0AH], eax
?_2546: mov edi, dword [esp+424H]
    lea ecx, [esp+18H]
    push edi
    lea edx, [esp+18H]
    push ecx
    lea eax, [esp+18H]
    push edx
    push eax
    call ?_2425
    add esp, 16
    test eax, eax
    jz ?_2550
?_2547: mov eax, dword [esp+10H]
    test eax, eax
    jnz ?_2550
    mov eax, dword [esp+14H]
    test eax, eax
    jz ?_2548
    mov edi, dword [eax+6H]
    jmp ?_2549
?_2548: mov eax, dword [esp+18H]
    test eax, eax
    jz ?_2549
    push 1
    push ?_5418
    push 3389
    push ?_5397
    call ?_0267
    add esp, 16
?_2549: lea ecx, [esp+18H]
    push edi
    lea edx, [esp+18H]
    push ecx
    lea eax, [esp+18H]
    push edx
    push eax
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2547
?_2550: mov byte [esi+28H], 0
    mov byte [esi+31H], 2
    mov eax, dword [esp+10H]
    test eax, eax
    jz ?_2551
    mov ecx, dword [eax+1H]
    mov dword [ebx], ecx
    jmp ?_2552
?_2551: mov dword [ebx], -1
?_2552: mov edx, dword [esi+2H]
    push 1
    push 477
    push edx
    call ?_2524
    xor ecx, ecx
    add esp, 12
    mov cx, word [esi]
    sub ecx, 307
    mov dword [eax+0EH], ecx
    mov dl, byte [esi]
    sub dl, 51
    mov byte [eax+1CH], dl
    jmp ?_2557
?_2553: mov dword [esi+20H], 15
    jmp ?_2557
?_2554: lea eax, [ebp-174H]
    cmp eax, 242
    ja ?_2557
    xor ecx, ecx
    mov cl, byte [?_2563+eax]
    jmp near [?_2562+ecx*4]
?_2555: mov dword [esi+20H], 6
    jmp ?_2557
?_2556: mov dword [ebx], 0
    mov dword [esi+20H], 0
?_2557: mov edx, dword [esp+1CH]
    mov al, byte [edx]
    cmp al, 23
    jz ?_2558
    cmp al, 32
    jz ?_2558
    cmp al, 37
    jnz ?_2559
?_2558: mov dword [ebx], 0
?_2559: mov eax, esi
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1040
    ret
ALIGN 4
?_2560:
    dd ?_2542
    dd ?_2540
    dd ?_2541
    dd ?_2543
    dd ?_2553
    dd ?_2557
?_2561: db 00H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 01H, 02H, 05H, 05H
    db 05H, 05H, 05H, 05H, 03H, 03H, 03H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 05H, 05H
    db 05H, 05H, 05H, 05H, 05H, 05H, 04H, 90H
?_2562:
    dd ?_2555
    dd ?_2556
    dd ?_2557
?_2563: db 00H, 02H, 00H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 01H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 01H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 02H, 02H, 02H, 02H, 02H, 02H
    db 02H, 02H, 01H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H, 90H, 90H, 90H, 90H
?_2564: sub esp, 524
    push esi
    mov esi, dword [esp+218H]
    test esi, esi
    push edi
    jnz ?_2566
    push 1
    push ?_5424
    push 3572
    push ?_5397
    call ?_0267
    add esp, 16
?_2565: pop edi
    xor eax, eax
    pop esi
    add esp, 524
    ret
