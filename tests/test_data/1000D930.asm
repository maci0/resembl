; ---- 1000D930 ----
?_1505:
    sub esp, 552
    mov eax, dword [?_5380]
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+238H]
    push edi
    xor edi, edi
    xor ebp, ebp
    mov dword [esi+1AH], eax
    mov eax, dword [esi+14H]
    xor ebx, ebx
    cmp eax, -1
    mov dword [esp+10H], edi
    mov dword [esp+14H], edi
    mov dword [esp+2CH], edi
    mov dword [esp+18H], edi
    mov dword [esp+20H], edi
    mov dword [esp+28H], edi
    mov dword [esp+30H], edi
    mov dword [esp+1CH], edi
    mov dword [esp+24H], edi
    je ?_1517
    push eax
    push esi
    call ?_1389
    lea ecx, [esp+2CH]
    mov dword [esi+14H], eax
    push eax
    lea edx, [esp+20H]
    push ecx
    lea eax, [esp+40H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1506
    push 8
    push ?_5300
    push 11269
    jmp ?_1546
?_1506: mov eax, dword [esp+30H]
    cmp eax, edi
    jz ?_1508
    lea ebx, [eax+5DH]
    mov ax, word [eax+27H]
    cmp ax, 65535
    mov dword [esp+28H], ebx
    jz ?_1507
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    lea ebp, [?_5632+ecx*4]
    jmp ?_1512
?_1507: xor ebp, ebp
    jmp ?_1512
?_1508: mov ecx, dword [esp+14H]
    cmp ecx, edi
    jz ?_1511
    mov ax, word [ecx]
    cmp ax, 42
    jz ?_1509
    cmp ax, 475
    jz ?_1509
    cmp ax, 476
    jz ?_1509
    cmp ax, 278
    jz ?_1509
    cmp ax, 477
    jnz ?_1510
?_1509: mov dword [esp+18H], ecx
?_1510: lea ebx, [ecx+14H]
    push ecx
    mov dword [esp+2CH], ebx
    call ?_2957
    mov ebp, eax
    add esp, 4
    cmp ebp, edi
    jnz ?_1512
    push 8
    push ?_5299
    push 11311
    jmp ?_1546
?_1511: mov eax, dword [esp+24H]
    mov ebp, eax
    lea ebx, [eax+178H]
    mov dword [esp+28H], ebx
?_1512: mov eax, dword [ebx]
    xor edx, edx
    mov dx, word [esi+18H]
    push edx
    push edi
    push 1
    push eax
    call ?_2482
    mov ebx, eax
    add esp, 16
    cmp ebx, edi
    jnz ?_1513
    mov ecx, dword [esi+8H]
    mov edx, dword [esi+1FH]
    xor eax, eax
    push ecx
    mov ax, word [esi+18H]
    push edx
    push eax
    lea ecx, [esp+44H]
    push ?_5298
    push ecx
    call ?_3039
    lea edx, [esp+4CH]
    push 8
    push edx
    push 11347
    push ?_5260
    call ?_0267
    add esp, 36
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 552
    ret
?_1513: mov eax, dword [esp+18H]
    cmp eax, edi
    jz ?_1515
    mov edi, dword [esi+1FH]
    push ebx
    push eax
    call ?_2978
    add esp, 8
    cmp eax, edi
    jge ?_1514
    mov ecx, dword [esi+8H]
    xor edx, edx
    mov dx, word [esi+18H]
    push ecx
    push edi
    push edx
    lea eax, [esp+44H]
    push ?_5297
    push eax
    call ?_3039
    lea ecx, [esp+4CH]
    push 8
    push ecx
    push 11381
    push ?_5260
    call ?_0267
    add esp, 36
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 552
    ret
?_1514: xor edi, edi
?_1515: mov eax, dword [esi+1FH]
    mov ecx, dword [ebx+0EH]
    cmp ecx, eax
    jge ?_1516
    mov edx, dword [esi+8H]
    lea ecx, [esp+38H]
    push edx
    push eax
    xor eax, eax
    mov ax, word [esi+18H]
    push eax
    push ?_5297
    push ecx
    call ?_3039
    lea edx, [esp+4CH]
    push 8
    push edx
    push 11415
    push ?_5260
    call ?_0267
    add esp, 36
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 552
    ret
?_1516: cmp dword [esi+23H], edi
    jz ?_1517
    cmp ebp, edi
    jz ?_1517
    mov al, byte [esi+1EH]
    mov ecx, dword [ebp+178H]
    push eax
    push ecx
    call ?_2929
    add esp, 8
?_1517: mov eax, dword [esi+10H]
    cmp eax, -1
    je ?_1531
    push eax
    push esi
    call ?_1389
    mov dword [esi+10H], eax
    push eax
    lea edx, [esp+30H]
    lea eax, [esp+20H]
    push edx
    lea ecx, [esp+2CH]
    push eax
    push ecx
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1518
    push 8
    push ?_5296
    push 11485
    jmp ?_1546
?_1518: mov eax, dword [esp+1CH]
    cmp eax, edi
    jz ?_1520
    lea edi, [eax+5DH]
    mov ax, word [eax+27H]
    cmp ax, 65535
    jz ?_1519
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea edx, [eax+eax*8]
    lea eax, [?_5632+edx*4]
    jmp ?_1527
?_1519: mov dword [esp+10H], 0
    jmp ?_1528
?_1520: mov ecx, dword [esp+14H]
    cmp ecx, edi
    jz ?_1526
    mov ax, word [ecx]
    cmp ax, 42
    jz ?_1521
    cmp ax, 475
    jz ?_1521
    cmp ax, 476
    jz ?_1521
    cmp ax, 278
    jnz ?_1522
?_1521: mov dword [esp+20H], ecx
    jmp ?_1523
?_1522:
    cmp ax, 477
    jnz ?_1525
?_1523: mov edx, dword [esi+1FH]
    xor eax, eax
    mov ax, word [esi+18H]
    push edx
    push eax
    push ecx
    call ?_2983
    mov ecx, dword [esi+1FH]
    add esp, 12
    cmp eax, ecx
    jge ?_1524
    push 8
    push ?_5295
    push 11547
    jmp ?_1546
?_1524: mov ecx, dword [esp+14H]
?_1525: push ecx
    lea edi, [ecx+14H]
    call ?_2957
    add esp, 4
    jmp ?_1527
?_1526: mov eax, dword [esp+24H]
    lea edi, [eax+178H]
?_1527: mov dword [esp+10H], eax
?_1528: mov edx, dword [?_5693]
    xor eax, eax
    mov ax, word [esi+18H]
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    cmp byte [eax+edx], 29
    jnz ?_1529
    mov dword [esp+2CH], 0
    jmp ?_1530
?_1529: push eax
    mov eax, dword [edi]
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    mov dword [esp+2CH], eax
?_1530: mov eax, dword [esi+23H]
    test eax, eax
    jz ?_1531
    mov eax, dword [esp+10H]
    test eax, eax
    jz ?_1531
    mov cl, byte [esi+1EH]
    mov edx, eax
    push ecx
    mov eax, dword [edx+178H]
    push eax
    call ?_2929
    mov ecx, dword [esi+1FH]
    add esp, 8
    imul ecx, dword [esi+23H]
    cmp eax, ecx
    jge ?_1531
    push 8
    push ?_5294
    push 11599
    jmp ?_1546
?_1531: mov edi, dword [esp+18H]
    test edi, edi
    jz ?_1533
    mov eax, dword [esp+10H]
    test eax, eax
    je ?_1534
    push ebx
    call ?_2957
    mov ecx, dword [esp+14H]
    add esp, 4
    cmp eax, ecx
    jz ?_1533
    mov eax, dword [ebx+1CH]
    test eax, eax
    jz ?_1533
    xor edx, edx
    mov dx, word [ebx]
    push edx
    push edi
    call ?_2980
    mov edx, eax
    push ebx
    imul edx, dword [ebx+1CH]
    shr edx, 2
    push edi
    mov dword [esp+44H], edx
    call ?_2978
    mov ecx, dword [esp+44H]
    add esp, 16
    sub eax, ecx
    mov ecx, dword [esi+1FH]
    cmp eax, ecx
    jnc ?_1532
    push 8
    push ?_5293
    push 11641
    jmp ?_1546
?_1532: mov edi, dword [esp+18H]
?_1533: mov eax, dword [esp+10H]
    test eax, eax
    jz ?_1534
    mov eax, dword [esp+1CH]
    test eax, eax
    jnz ?_1534
    mov eax, dword [esp+20H]
    test eax, eax
    jnz ?_1534
    mov eax, dword [esp+14H]
    test eax, eax
    jnz ?_1534
    mov edx, dword [esi+1FH]
    mov ecx, dword [esp+10H]
    xor eax, eax
    push edx
    mov ax, word [esi+18H]
    push eax
    push ecx
    call ?_3002
    add esp, 12
    mov dword [esi+1FH], eax
    test eax, eax
    je ?_1547
?_1534: mov eax, dword [esi+23H]
    test eax, eax
    jz ?_1536
    mov eax, dword [esp+20H]
    test eax, eax
    jnz ?_1535
    mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1535
    cmp word [eax], 477
    jnz ?_1535
    xor edx, edx
    xor eax, eax
    mov dx, word [esi+18H]
    mov al, byte [?_5532]
    push edx
    push eax
    call ?_2458
    add esp, 8
    test eax, eax
    jz ?_1535
    mov ecx, dword [esi+1FH]
    mov edx, dword [eax+18H]
    add edx, ecx
    mov dword [eax+18H], edx
?_1535: test edi, edi
    jz ?_1536
    cmp word [edi], 477
    jnz ?_1536
    xor edx, edx
    xor eax, eax
    mov dx, word [esi+18H]
    mov al, byte [?_5532]
    push edx
    push eax
    call ?_2458
    add esp, 8
    test eax, eax
    jz ?_1536
    mov ecx, dword [esi+1FH]
    mov edx, dword [eax+1CH]
    add edx, ecx
    mov dword [eax+1CH], edx
?_1536: cmp dword [esi+14H], -1
    je ?_1543
    mov edx, dword [esi+1FH]
    mov ecx, dword [ebx+0EH]
    sub ecx, edx
    mov eax, ecx
    mov dword [ebx+0EH], ecx
    test eax, eax
    jg ?_1538
    mov edx, dword [?_5693]
    xor eax, eax
    mov ax, word [esi+18H]
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    mov cl, byte [eax+edx]
    cmp cl, 2
    jz ?_1539
    cmp cl, 6
    jz ?_1539
    push eax
    mov eax, dword [esp+2CH]
    push eax
    call ?_2502
?_1537: add esp, 8
?_1538: mov eax, dword [esi+23H]
    test eax, eax
    je ?_1543
    imul eax, dword [esi+1FH]
    xor ecx, ecx
    push eax
    mov cl, byte [esi+1EH]
    xor edx, edx
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    lea ecx, [eax+eax*2]
    mov eax, dword [ebp+4H]
    mov dx, word [?_5672+ecx*4]
    push edx
    push eax
    call ?_2564
    add esp, 12
    test edi, edi
    jz ?_1542
    mov ax, word [edi]
    cmp ax, 475
    jnz ?_1541
    mov ecx, dword [esi+23H]
    mov eax, dword [ebp+1A4H]
    imul ecx, dword [esi+1FH]
    add eax, ecx
    mov dword [ebp+1A4H], eax
    jmp ?_1543
?_1539: mov ecx, dword [esp+30H]
    test ecx, ecx
    jz ?_1540
    push eax
    push ecx
    call ?_2752
    jmp ?_1537
?_1540: push 8
    push ?_5292
    push 11759
    jmp ?_1546
?_1541:
    cmp ax, 476
    jnz ?_1542
    mov edx, dword [esi+23H]
    mov eax, dword [ebp+1A0H]
    imul edx, dword [esi+1FH]
    add eax, edx
    mov dword [ebp+1A0H], eax
    jmp ?_1543
?_1542: mov eax, dword [esi+23H]
    mov ecx, dword [ebp+19CH]
    imul eax, dword [esi+1FH]
    add ecx, eax
    mov dword [ebp+19CH], ecx
?_1543: mov edx, dword [esi+10H]
    mov ebx, dword [esp+2CH]
    cmp edx, -1
    je ?_1554
    test ebx, ebx
    je ?_1545
    mov ecx, dword [esi+1FH]
    mov eax, dword [ebx+0EH]
    add eax, ecx
    mov dword [ebx+0EH], eax
?_1544: xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    mov ecx, dword [ebx+2H]
    lea eax, [eax+eax*8]
    mov dword [?_5768+eax*4], ecx
    mov eax, dword [esi+23H]
    test eax, eax
    je ?_1554
    mov ecx, dword [esp+10H]
    test ecx, ecx
    je ?_1554
    imul eax, dword [esi+1FH]
    xor ecx, ecx
    push eax
    mov cl, byte [esi+1EH]
    mov edi, dword [esp+14H]
    mov eax, ecx
    shl eax, 6
    sub eax, ecx
    mov ecx, dword [edi+4H]
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [?_5672+edx*4]
    push eax
    push ecx
    call ?_2572
    mov eax, dword [esp+2CH]
    add esp, 12
    test eax, eax
    je ?_1556
    mov ax, word [eax]
    cmp ax, 475
    jne ?_1553
    mov edx, dword [esi+23H]
    mov eax, dword [edi+1A0H]
    imul edx, dword [esi+1FH]
    add eax, edx
    mov dword [edi+1A0H], eax
    jmp ?_1554
?_1545: mov ecx, dword [?_5693]
    xor eax, eax
    mov ax, word [esi+18H]
    mov edi, eax
    shl edi, 6
    add ecx, edi
    mov cl, byte [eax+ecx]
    cmp cl, 2
    je ?_1552
    cmp cl, 6
    je ?_1552
    mov ecx, dword [esi+1FH]
    push ecx
    push eax
    push edx
    call ?_2524
    mov ebx, eax
    add esp, 12
    test ebx, ebx
    jnz ?_1548
    push 8
    push ?_5291
    push 11869
?_1546: push ?_5260
    call ?_0267
    add esp, 16
?_1547: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 552
    ret
?_1548: mov ecx, dword [esp+20H]
    test ecx, ecx
    je ?_1544
    mov edi, dword [?_5693]
    xor eax, eax
    mov ax, word [esi+18H]
    mov edx, eax
    shl edx, 6
    add edi, edx
    add eax, edi
    mov edi, dword [ebx+0EH]
    inc edi
    mov dword [ebx+0EH], edi
    mov al, byte [eax]
    cmp al, 23
    jz ?_1549
    cmp al, 37
    jne ?_1544
?_1549: mov ax, word [ecx]
    cmp ax, 42
    jz ?_1550
    cmp ax, 278
    jne ?_1544
?_1550: mov eax, dword [esp+10H]
    test eax, eax
    je ?_1544
    mov al, byte [eax+2H]
    cmp al, 6
    jz ?_1551
    cmp al, 7
    jne ?_1544
?_1551: mov dword [ebx+1CH], 4
    jmp ?_1544
?_1552: mov ecx, dword [esp+1CH]
    test ecx, ecx
    je ?_1557
    push eax
    push ecx
    call ?_2723
    mov ebx, eax
    add esp, 8
    test ebx, ebx
    jne ?_1544
    push 8
    push ?_5290
    push 11833
    jmp ?_1546
?_1553:
    cmp ax, 476
    jnz ?_1556
    mov eax, dword [esi+23H]
    mov ecx, dword [edi+1A4H]
    imul eax, dword [esi+1FH]
    add ecx, eax
    mov dword [edi+1A4H], ecx
?_1554: mov eax, dword [esp+240H]
    test eax, eax
    jz ?_1555
    mov byte [eax], 1
    mov ecx, dword [esi+10H]
    cmp ecx, -1
    jz ?_1555
    mov byte [eax+1H], 3
    mov dword [eax+6H], ebx
?_1555: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 552
    ret
?_1556: mov ecx, dword [esi+23H]
    mov eax, dword [edi+198H]
    imul ecx, dword [esi+1FH]
    add eax, ecx
    mov dword [edi+198H], eax
    jmp ?_1554
